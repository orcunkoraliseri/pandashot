#import <CoreGraphics/CoreGraphics.h>
#import <Foundation/Foundation.h>
#import <PDFKit/PDFKit.h>

// Compares a one-page PDF with a small picture (RGB, w x h) of the same page on screen.
// Returns the share of 8x8 blocks that look different, or -1 if there is not exactly one page.
double pandashot_mac_page_difference(const uint8_t *pdf, size_t len, const uint8_t *rgb, size_t w, size_t h) {
    @autoreleasepool {
        CFDataRef data = CFDataCreate(NULL, pdf, (CFIndex)len);
        CGDataProviderRef provider = CGDataProviderCreateWithCFData(data);
        CGPDFDocumentRef doc = CGPDFDocumentCreateWithProvider(provider);
        CGDataProviderRelease(provider);
        CFRelease(data);
        if (!doc || CGPDFDocumentGetNumberOfPages(doc) != 1) {
            if (doc) CGPDFDocumentRelease(doc);
            return -1;
        }
        CGPDFPageRef page = CGPDFDocumentGetPage(doc, 1);
        CGRect box = CGPDFPageGetBoxRect(page, kCGPDFMediaBox);
        CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGContextRef ctx = CGBitmapContextCreate(NULL, w, h, 8, w * 4, space,
                                                 (CGBitmapInfo)kCGImageAlphaNoneSkipLast);
        CGColorSpaceRelease(space);
        if (!ctx || box.size.width <= 0 || box.size.height <= 0) {
            if (ctx) CGContextRelease(ctx);
            CGPDFDocumentRelease(doc);
            return 1;
        }
        CGContextSetRGBFillColor(ctx, 1, 1, 1, 1);
        CGContextFillRect(ctx, CGRectMake(0, 0, w, h));
        CGContextScaleCTM(ctx, w / box.size.width, h / box.size.height);
        CGContextTranslateCTM(ctx, -box.origin.x, -box.origin.y);
        CGContextDrawPDFPage(ctx, page);
        const uint8_t *drawn = CGBitmapContextGetData(ctx);
        size_t blocks = 0, bad = 0;
        for (size_t by = 0; by + 8 <= h; by += 8) {
            for (size_t bx = 0; bx + 8 <= w; bx += 8) {
                long d[3] = {0, 0, 0};
                for (size_t y = by; y < by + 8; y++) {
                    for (size_t x = bx; x < bx + 8; x++) {
                        for (int c = 0; c < 3; c++) {
                            d[c] += (long)drawn[(y * w + x) * 4 + c] - (long)rgb[(y * w + x) * 3 + c];
                        }
                    }
                }
                blocks++;
                if (labs(d[0]) + labs(d[1]) + labs(d[2]) > 3 * 64 * 24) bad++;
            }
        }
        CGContextRelease(ctx);
        CGPDFDocumentRelease(doc);
        return blocks ? (double)bad / (double)blocks : 0;
    }
}

// Share of words found at their place. `words` is JSON: [[text, x, y, w, h], ...] in points,
// measured from the top left corner of the visible page.
double pandashot_mac_words_in_place(const uint8_t *pdf, size_t len, const char *words, int backwards) {
    @autoreleasepool {
        PDFDocument *doc = [[PDFDocument alloc] initWithData:[NSData dataWithBytes:pdf length:len]];
        PDFPage *page = [doc pageAtIndex:0];
        NSArray *rows = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:words length:strlen(words)]
                                                        options:0 error:nil];
        if (!page || ![rows isKindOfClass:[NSArray class]]) return 0;
        if (rows.count == 0) return 1;
        NSRect box = [page boundsForBox:kPDFDisplayBoxMediaBox];
        const double near = 18; // One line of text.
        NSUInteger found = 0;
        for (NSArray *r in rows) {
            double x = [r[1] doubleValue], y = [r[2] doubleValue], w = [r[3] doubleValue], h = [r[4] doubleValue];
            NSRect rect = NSMakeRect(NSMinX(box) + x - near, NSMaxY(box) - y - h - near, w + 2 * near, h + 2 * near);
            NSString *text = [page selectionForRect:rect].string ?: @"";
            BOOL hit = [text rangeOfString:r[0] options:NSCaseInsensitiveSearch].location != NSNotFound;
            if (!hit && backwards) {
                NSMutableString *back = [NSMutableString string];
                for (NSUInteger i = text.length; i > 0; i--) [back appendFormat:@"%C", [text characterAtIndex:i - 1]];
                hit = [back rangeOfString:r[0] options:NSCaseInsensitiveSearch].location != NSNotFound;
            }
            if (hit) found++;
        }
        return (double)found / (double)rows.count;
    }
}
