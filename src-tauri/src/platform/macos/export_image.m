#import <CoreGraphics/CoreGraphics.h>
#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#include <string.h>

// Returns the page image of a PandaShot PDF with its exact stored pixels, or NULL.
static CGImageRef copy_shot_image(CGPDFDocumentRef doc, double *out_dpi) {
    CGPDFPageRef page = CGPDFDocumentGetPage(doc, 1);
    if (!page) return NULL;
    CGPDFDictionaryRef res = NULL, xobjects = NULL, dict = NULL;
    CGPDFStreamRef stream = NULL;
    CGPDFInteger w = 0, h = 0, bpc = 0;
    if (!CGPDFDictionaryGetDictionary(CGPDFPageGetDictionary(page), "Resources", &res)
        || !CGPDFDictionaryGetDictionary(res, "XObject", &xobjects)
        || !CGPDFDictionaryGetStream(xobjects, "Im0", &stream)) return NULL;
    dict = CGPDFStreamGetDictionary(stream);
    if (!CGPDFDictionaryGetInteger(dict, "Width", &w)
        || !CGPDFDictionaryGetInteger(dict, "Height", &h)
        || !CGPDFDictionaryGetInteger(dict, "BitsPerComponent", &bpc)
        || w <= 0 || h <= 0 || bpc != 8) return NULL;

    CGPDFDataFormat fmt = CGPDFDataFormatRaw;
    CFDataRef pixels = CGPDFStreamCopyData(stream, &fmt);
    if (!pixels) return NULL;
    if (fmt != CGPDFDataFormatRaw || CFDataGetLength(pixels) != (CFIndex)(w * h * 3)) {
        CFRelease(pixels);
        return NULL;
    }

    CGColorSpaceRef space = NULL;
    CGPDFArrayRef cs = NULL;
    CGPDFStreamRef icc = NULL;
    if (CGPDFDictionaryGetArray(dict, "ColorSpace", &cs) && CGPDFArrayGetStream(cs, 1, &icc)) {
        CFDataRef iccData = CGPDFStreamCopyData(icc, &fmt);
        if (iccData) {
            space = CGColorSpaceCreateWithICCData(iccData);
            CFRelease(iccData);
        }
    }
    if (!space) space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);

    CGDataProviderRef provider = CGDataProviderCreateWithCFData(pixels);
    CGImageRef image = CGImageCreate(w, h, 8, 24, w * 3, space, (CGBitmapInfo)kCGImageAlphaNone,
                                     provider, NULL, false, kCGRenderingIntentDefault);
    CGDataProviderRelease(provider);
    CGColorSpaceRelease(space);
    CFRelease(pixels);

    double page_w = CGPDFPageGetBoxRect(page, kCGPDFMediaBox).size.width;
    *out_dpi = page_w > 0 ? 72.0 * (double)w / page_w : 72.0;
    return image;
}

// Draws a web page PDF (real text, no single page image) as a picture.
static CGImageRef draw_page(CGPDFDocumentRef doc, double *out_dpi) {
    CGPDFPageRef page = CGPDFDocumentGetPage(doc, 1);
    if (!page) return NULL;
    CGRect box = CGPDFPageGetBoxRect(page, kCGPDFMediaBox);
    if (box.size.width <= 0 || box.size.height <= 0) return NULL;
    // 288 dpi, less for very long pages to save memory.
    double scale = MIN(4.0, sqrt(130e6 / (box.size.width * box.size.height)));
    size_t w = (size_t)round(box.size.width * scale), h = (size_t)round(box.size.height * scale);
    CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef ctx = CGBitmapContextCreate(NULL, w, h, 8, 0, space,
                                             (CGBitmapInfo)kCGImageAlphaNoneSkipLast);
    CGColorSpaceRelease(space);
    if (!ctx) return NULL;
    CGContextSetRGBFillColor(ctx, 1, 1, 1, 1);
    CGContextFillRect(ctx, CGRectMake(0, 0, w, h));
    CGContextScaleCTM(ctx, scale, scale);
    CGContextTranslateCTM(ctx, -box.origin.x, -box.origin.y);
    CGContextDrawPDFPage(ctx, page);
    CGImageRef image = CGBitmapContextCreateImage(ctx);
    CGContextRelease(ctx);
    *out_dpi = 72.0 * scale;
    return image;
}

// Writes the Shot in `pdf_path` to `dest` as "png", "jpeg" or "tiff".
// Returns 0 on success, 1 if the PDF has no Shot image, 2 if writing failed.
int pandashot_mac_export_image(const char *pdf_path, const char *dest, const char *format) {
    @autoreleasepool {
        UTType *type = UTTypePNG;
        NSMutableDictionary *props = [NSMutableDictionary dictionary];
        if (strcmp(format, "jpeg") == 0) {
            type = UTTypeJPEG;
            props[(id)kCGImageDestinationLossyCompressionQuality] = @0.92;
        } else if (strcmp(format, "tiff") == 0) {
            type = UTTypeTIFF;
            props[(id)kCGImagePropertyTIFFDictionary] = @{ (id)kCGImagePropertyTIFFCompression: @5 }; // LZW
        }

        NSURL *src = [NSURL fileURLWithFileSystemRepresentation:pdf_path isDirectory:NO relativeToURL:nil];
        CGPDFDocumentRef doc = CGPDFDocumentCreateWithURL((__bridge CFURLRef)src);
        if (!doc) return 1;
        double dpi = 72.0;
        CGImageRef image = copy_shot_image(doc, &dpi);
        if (!image) image = draw_page(doc, &dpi);
        CGPDFDocumentRelease(doc);
        if (!image) return 1;

        // Same on-screen size as the PDF page when opened at 100%.
        props[(id)kCGImagePropertyDPIWidth] = @(dpi);
        props[(id)kCGImagePropertyDPIHeight] = @(dpi);

        NSURL *out = [NSURL fileURLWithFileSystemRepresentation:dest isDirectory:NO relativeToURL:nil];
        BOOL ok = NO;
        CGImageDestinationRef writer = CGImageDestinationCreateWithURL(
            (__bridge CFURLRef)out, (__bridge CFStringRef)type.identifier, 1, NULL);
        if (writer) {
            CGImageDestinationAddImage(writer, image, (__bridge CFDictionaryRef)props);
            ok = CGImageDestinationFinalize(writer);
            CFRelease(writer);
        }
        CGImageRelease(image);
        return ok ? 0 : 2;
    }
}
