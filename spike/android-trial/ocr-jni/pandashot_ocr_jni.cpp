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

}  // namespace

extern "C" JNIEXPORT jstring JNICALL
Java_org_pandashot_trial_NativeOcr_nativeRecognizePng(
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

    if (forceHangMs > 0) {
        int64_t remaining = static_cast<int64_t>(forceHangMs);
        while (remaining > 0) {
            int64_t step = std::min<int64_t>(remaining, 50);
            std::this_thread::sleep_for(std::chrono::milliseconds(step));
            remaining -= step;
        }
    }

    const std::string pngPath = jstringToStdString(env, jPngPath);
    const std::string tessdataDir = jstringToStdString(env, jTessdataDir);
    const std::string langSpec = jstringToStdString(env, jLangSpec);
    const std::string tsvOutPath = jstringToStdString(env, jTsvOutPath);

    if (pngPath.empty() || tessdataDir.empty() || langSpec.empty() || tsvOutPath.empty()) {
        return env->NewStringUTF(makeErrorJson("Missing required OCR arguments").c_str());
    }

    // Verify all requested traineddata files exist before Tesseract init.
    {
        std::istringstream ss(langSpec);
        std::string token;
        while (std::getline(ss, token, '+')) {
            if (token.empty()) continue;
            std::string trainedPath = tessdataDir + "/" + token + ".traineddata";
            if (!fileExists(trainedPath)) {
                return env->NewStringUTF(
                    makeErrorJson("OCR language data missing: " + trainedPath).c_str()
                );
            }
        }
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

    const size_t totalPx = static_cast<size_t>(width) * static_cast<size_t>(height);
    const size_t stride = std::max<size_t>(1, totalPx / 500000);
    double lumSum = 0.0;
    uint64_t lumCount = 0;

    for (size_t idx = 0; idx < totalPx; idx += stride) {
        int y = static_cast<int>(idx / static_cast<size_t>(width));
        int x = static_cast<int>(idx % static_cast<size_t>(width));
        l_int32 r = 0, g = 0, b = 0;
        extractRGBValues(data[y * wpl + x], &r, &g, &b);
        lumSum += 0.299 * r + 0.587 * g + 0.114 * b;
        lumCount++;
    }
    const double meanLum = (lumCount == 0) ? 255.0 : (lumSum / static_cast<double>(lumCount));
    const bool invert = meanLum < 128.0;

    std::vector<uint8_t> rgb(totalPx * 3);
    for (int y = 0; y < height; ++y) {
        l_uint32* row = data + y * wpl;
        uint8_t* dst = rgb.data() + static_cast<size_t>(y) * static_cast<size_t>(width) * 3;
        for (int x = 0; x < width; ++x) {
            l_int32 r = 0, g = 0, b = 0;
            extractRGBValues(row[x], &r, &g, &b);
            if (invert) {
                dst[x * 3 + 0] = static_cast<uint8_t>(255 - r);
                dst[x * 3 + 1] = static_cast<uint8_t>(255 - g);
                dst[x * 3 + 2] = static_cast<uint8_t>(255 - b);
            } else {
                dst[x * 3 + 0] = static_cast<uint8_t>(r);
                dst[x * 3 + 1] = static_cast<uint8_t>(g);
                dst[x * 3 + 2] = static_cast<uint8_t>(b);
            }
        }
    }
    pixDestroy(&pix32);

    int dpi = static_cast<int>(std::llround(72.0 * scale));
    if (dpi < 70) dpi = 70;
    if (dpi > 600) dpi = 600;

    tesseract::TessBaseAPI api;
    if (api.Init(tessdataDir.c_str(), langSpec.c_str(), tesseract::OEM_LSTM_ONLY) != 0) {
        LOGE("TessBaseAPI::Init failed for %s", langSpec.c_str());
        return env->NewStringUTF(makeErrorJson("Tesseract init failed for " + langSpec).c_str());
    }
    api.SetPageSegMode(tesseract::PSM_AUTO);
    api.SetImage(rgb.data(), width, height, 3, width * 3);
    api.SetSourceResolution(dpi);

    char* tsvChars = api.GetTSVText(0);
    if (!tsvChars) {
        api.End();
        return env->NewStringUTF(makeErrorJson("Tesseract GetTSVText returned null").c_str());
    }

    std::string tsv(tsvChars);
    delete[] tsvChars;
    api.End();

    std::ofstream ofs(tsvOutPath, std::ios::binary | std::ios::trunc);
    if (!ofs) {
        return env->NewStringUTF(makeErrorJson("Failed to write TSV file: " + tsvOutPath).c_str());
    }
    ofs.write(tsv.data(), static_cast<std::streamsize>(tsv.size()));
    ofs.close();
    if (!ofs) {
        return env->NewStringUTF(makeErrorJson("Failed to flush TSV file: " + tsvOutPath).c_str());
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
    return env->NewStringUTF(res.str().c_str());
}
