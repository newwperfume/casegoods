#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc < 4) {
            fprintf(stderr, "Usage: rasterize-pdf <pdfPath> <page1Based> <outPngPath> [dpi=216]\n");
            return 1;
        }
        NSString *pdfPath = [NSString stringWithUTF8String:argv[1]];
        int pageNum = atoi(argv[2]);
        NSString *outPath = [NSString stringWithUTF8String:argv[3]];
        double dpi = (argc >= 5) ? atof(argv[4]) : 216.0;
        CGFloat scale = (CGFloat)(dpi / 72.0);

        NSURL *pdfUrl = [NSURL fileURLWithPath:pdfPath];
        CGPDFDocumentRef doc = CGPDFDocumentCreateWithURL((__bridge CFURLRef)pdfUrl);
        if (!doc) {
            fprintf(stderr, "Unable to open PDF: %s\n", argv[1]);
            return 1;
        }
        CGPDFPageRef page = CGPDFDocumentGetPage(doc, (size_t)pageNum);
        if (!page) {
            fprintf(stderr, "Unable to open page %d\n", pageNum);
            CGPDFDocumentRelease(doc);
            return 1;
        }

        CGRect box = CGPDFPageGetBoxRect(page, kCGPDFMediaBox);
        size_t width = (size_t)llround(box.size.width * scale);
        size_t height = (size_t)llround(box.size.height * scale);

        CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
        CGContextRef ctx = CGBitmapContextCreate(
            NULL, width, height, 8, 0, cs,
            (CGBitmapInfo)kCGImageAlphaPremultipliedLast
        );
        CGColorSpaceRelease(cs);
        if (!ctx) {
            CGPDFDocumentRelease(doc);
            return 1;
        }

        CGContextSetRGBFillColor(ctx, 1.0, 1.0, 1.0, 1.0);
        CGContextFillRect(ctx, CGRectMake(0, 0, (CGFloat)width, (CGFloat)height));
        CGContextSetInterpolationQuality(ctx, kCGInterpolationHigh);
        CGContextSetShouldAntialias(ctx, true);
        CGContextSetAllowsAntialiasing(ctx, true);
        CGContextScaleCTM(ctx, scale, scale);
        CGContextDrawPDFPage(ctx, page);

        CGImageRef img = CGBitmapContextCreateImage(ctx);
        CGContextRelease(ctx);
        CGPDFDocumentRelease(doc);
        if (!img) return 1;

        NSURL *outUrl = [NSURL fileURLWithPath:outPath];
        CGImageDestinationRef dest = CGImageDestinationCreateWithURL(
            (__bridge CFURLRef)outUrl,
            (__bridge CFStringRef)UTTypePNG.identifier,
            1, NULL
        );
        if (!dest) {
            CGImageRelease(img);
            return 1;
        }
        CGImageDestinationAddImage(dest, img, NULL);
        bool ok = CGImageDestinationFinalize(dest);
        CFRelease(dest);
        CGImageRelease(img);
        return ok ? 0 : 1;
    }
}
