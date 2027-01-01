#include <jni.h>
#include <android/log.h>
#include <leptonica/allheaders.h>
#include <tesseract/baseapi.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <sstream>
#include <string>
#include <sys/stat.h>
#include <thread>
#include <vector>

#define LOG_TAG "PandaShotOcr"
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

namespace {

std::string jstringToStdString(JNIEnv* env, jstring jstr) {
    if (!jstr) return "";
    const char* chars = env->GetStringUTFChars(jstr, nullptr);
    if (!chars) return "";
    std::string out(chars);
    env->ReleaseStringUTFChars(jstr, chars);
    return out;
}

std::string jsonEscape(const std::string& input) {
    std::string out;
    out.reserve(input.size() + 16);
    for (unsigned char c : input) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    return out;
}

std::string makeErrorJson(const std::string& msg) {
    return "{\"ok\":false,\"error\":\"" + jsonEscape(msg) + "\"}";
}

bool fileExists(const std::string& path) {
    struct stat st {};
    return stat(path.c_str(), &st) == 0 && S_ISREG(st.st_mode);
}

int countTsvWords(const std::string& tsv) {
    int count = 0;
    std::istringstream iss(tsv);
    std::string line;
    bool first = true;
    while (std::getline(iss, line)) {
        if (first) {
            first = false;
            continue;
        }
        if (line.size() < 2 || line[0] != '5' || line[1] != '\t') {
            continue;
        }
        int tabs = 0;
        size_t pos = 0;
        while (tabs < 11 && pos < line.size()) {
            if (line[pos] == '\t') tabs++;
            pos++;
        }
        if (tabs == 11 && pos < line.size()) {
            std::string word = line.substr(pos);
            while (!word.empty() && (word.back() == '\r' || word.back() == ' ' || word.back() == '\t')) {
                word.pop_back();
            }
            size_t start = 0;
            while (start < word.size() && (word[start] == ' ' || word[start] == '\t')) {
                start++;
            }
            if (start < word.size()) {
                count++;
            }
        }
    }
    return count;
}

std::string checkTrainedData(const std::string& tessdataDir, const std::string& langSpec) {
    std::istringstream ss(langSpec);
    std::string token;
    bool any = false;
    while (std::getline(ss, token, '+')) {
        if (token.empty()) continue;
        any = true;
        std::string trainedPath = tessdataDir + "/" + token + ".traineddata";
        if (!fileExists(trainedPath)) {
            return "OCR language data missing: " + trainedPath;
        }
    }
    if (!any) {
        return "Empty OCR language specification";
    }
    return "";
}

std::string runTesseractOnRgb(
    std::vector<uint8_t>& rgb,
    int width,
    int height,
    const std::string& tessdataDir,
    const std::string& langSpec,
    double scale,
    const std::string& tsvOutPath,
    const std::chrono::steady_clock::time_point& start
) {
    const size_t totalPx = static_cast<size_t>(width) * static_cast<size_t>(height);
    const size_t stride = std::max<size_t>(1, totalPx / 500000);
    double lumSum = 0.0;
    uint64_t lumCount = 0;
    for (size_t idx = 0; idx < totalPx; idx += stride) {
        size_t base = idx * 3;
        lumSum += 0.299 * rgb[base] + 0.587 * rgb[base + 1] + 0.114 * rgb[base + 2];
        lumCount++;
    }
    const double meanLum = (lumCount == 0) ? 255.0 : (lumSum / static_cast<double>(lumCount));
    const bool invert = meanLum < 128.0;
    if (invert) {
        for (uint8_t& b : rgb) {
            b = static_cast<uint8_t>(255 - b);
        }
    }

    int dpi = static_cast<int>(std::llround(72.0 * scale));
    if (dpi < 70) dpi = 70;
    if (dpi > 600) dpi = 600;

    tesseract::TessBaseAPI api;
    if (api.Init(tessdataDir.c_str(), langSpec.c_str(), tesseract::OEM_LSTM_ONLY) != 0) {
        LOGE("TessBaseAPI::Init failed for %s", langSpec.c_str());
        return makeErrorJson("Tesseract init failed for " + langSpec);
    }
    api.SetPageSegMode(tesseract::PSM_AUTO);
    api.SetImage(rgb.data(), width, height, 3, width * 3);
    api.SetSourceResolution(dpi);

    char* tsvChars = api.GetTSVText(0);
    if (!tsvChars) {
        api.End();
        return makeErrorJson("Tesseract GetTSVText returned null");
    }

    std::string tsv(tsvChars);
    delete[] tsvChars;
    api.End();

    std::ofstream ofs(tsvOutPath, std::ios::binary | std::ios::trunc);
    if (!ofs) {
        return makeErrorJson("Failed to write TSV file: " + tsvOutPath);
    }
    ofs.write(tsv.data(), static_cast<std::streamsize>(tsv.size()));
    ofs.close();
    if (!ofs) {
        return makeErrorJson("Failed to flush TSV file: " + tsvOutPath);
    }

    const auto elapsedMs = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - start
    ).count();
    const int wordCount = countTsvWords(tsv);

    std::ostringstream res;
    res << "{\"ok\":true"
        << ",\"elapsed_ms\":" << elapsedMs
        << ",\"inverted\":" << (invert ? "true" : "false")
        << ",\"mean_lum\":" << meanLum
        << ",\"dpi\":" << dpi
        << ",\"word_count\":" << wordCount
        << "}";
    return res.str();
}

void maybeSleepHang(jlong forceHangMs) {
    if (forceHangMs > 0) {
        int64_t remaining = static_cast<int64_t>(forceHangMs);
        while (remaining > 0) {
            int64_t step = std::min<int64_t>(remaining, 50);
            std::this_thread::sleep_for(std::chrono::milliseconds(step));
            remaining -= step;
        }
    }
}

}  // namespace

extern "C" JNIEXPORT jstring JNICALL
Java_org_pandashot_android_ocr_NativeOcr_nativeRecognizePng(
    JNIEnv* env,
    jclass /* clazz */,
    jstring jPngPath,
    jstring jTessdataDir,
    jstring jLangSpec,
    jdouble scale,
    jstring jTsvOutPath,
    jlong forceHangMs
) {
    const auto start = std::chrono::steady_clock::now();
    maybeSleepHang(forceHangMs);

    const std::string pngPath = jstringToStdString(env, jPngPath);
    const std::string tessdataDir = jstringToStdString(env, jTessdataDir);
    const std::string langSpec = jstringToStdString(env, jLangSpec);
    const std::string tsvOutPath = jstringToStdString(env, jTsvOutPath);

    if (pngPath.empty() || tessdataDir.empty() || langSpec.empty() || tsvOutPath.empty()) {
        return env->NewStringUTF(makeErrorJson("Missing required OCR arguments").c_str());
    }

    std::string dataErr = checkTrainedData(tessdataDir, langSpec);
    if (!dataErr.empty()) {
        return env->NewStringUTF(makeErrorJson(dataErr).c_str());
    }

    Pix* raw = pixRead(pngPath.c_str());
    if (!raw) {
        return env->NewStringUTF(makeErrorJson("Failed to read PNG: " + pngPath).c_str());
    }

    Pix* pix32 = pixConvertTo32(raw);
    pixDestroy(&raw);
    if (!pix32) {
        return env->NewStringUTF(makeErrorJson("Failed to convert image to 32-bit RGB").c_str());
    }

    const int width = pixGetWidth(pix32);
    const int height = pixGetHeight(pix32);
    const int wpl = pixGetWpl(pix32);
    l_uint32* data = pixGetData(pix32);
    std::vector<uint8_t> rgb(static_cast<size_t>(width) * static_cast<size_t>(height) * 3);
    for (int y = 0; y < height; ++y) {
        l_uint32* row = data + y * wpl;
        uint8_t* dst = rgb.data() + static_cast<size_t>(y) * static_cast<size_t>(width) * 3;
        for (int x = 0; x < width; ++x) {
            l_int32 r = 0, g = 0, b = 0;
            extractRGBValues(row[x], &r, &g, &b);
            dst[x * 3 + 0] = static_cast<uint8_t>(r);
            dst[x * 3 + 1] = static_cast<uint8_t>(g);
            dst[x * 3 + 2] = static_cast<uint8_t>(b);
        }
    }
    pixDestroy(&pix32);

    std::string res = runTesseractOnRgb(rgb, width, height, tessdataDir, langSpec, scale, tsvOutPath, start);
    return env->NewStringUTF(res.c_str());
}

extern "C" JNIEXPORT jstring JNICALL
Java_org_pandashot_android_ocr_NativeOcr_nativeRecognizeRgb(
    JNIEnv* env,
    jclass /* clazz */,
    jstring jRgbPath,
    jint width,
    jint height,
    jstring jTessdataDir,
    jstring jLangSpec,
    jdouble scale,
    jstring jTsvOutPath,
    jlong forceHangMs
) {
    const auto start = std::chrono::steady_clock::now();
    maybeSleepHang(forceHangMs);

    const std::string rgbPath = jstringToStdString(env, jRgbPath);
    const std::string tessdataDir = jstringToStdString(env, jTessdataDir);
    const std::string langSpec = jstringToStdString(env, jLangSpec);
    const std::string tsvOutPath = jstringToStdString(env, jTsvOutPath);

    if (rgbPath.empty() || tessdataDir.empty() || langSpec.empty() || tsvOutPath.empty() || width <= 0 || height <= 0) {
        return env->NewStringUTF(makeErrorJson("Invalid RGB OCR arguments").c_str());
    }

    std::string dataErr = checkTrainedData(tessdataDir, langSpec);
    if (!dataErr.empty()) {
        return env->NewStringUTF(makeErrorJson(dataErr).c_str());
    }

    const size_t expected = static_cast<size_t>(width) * static_cast<size_t>(height) * 3;
    std::ifstream ifs(rgbPath, std::ios::binary);
    if (!ifs) {
        return env->NewStringUTF(makeErrorJson("Failed to open RGB file: " + rgbPath).c_str());
    }
    std::vector<uint8_t> rgb(expected);
    ifs.read(reinterpret_cast<char*>(rgb.data()), static_cast<std::streamsize>(expected));
    if (!ifs || static_cast<size_t>(ifs.gcount()) != expected) {
        return env->NewStringUTF(makeErrorJson("RGB file shorter than expected dimensions").c_str());
    }

    std::string res = runTesseractOnRgb(rgb, width, height, tessdataDir, langSpec, scale, tsvOutPath, start);
    return env->NewStringUTF(res.c_str());
}
