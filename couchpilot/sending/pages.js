// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// Turns pages of a PDF into pictures for the TV, with what macOS has built in. pages.js <pdf> <folder> <first> <last>, prints how many it has.
ObjC.import("PDFKit"); ObjC.import("AppKit");
function run([from, to, first, last]) {
  const d = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(from)); if (d.isNil()) return "0"
  const n = d.pageCount
  for (let i = +first; i < Math.min(n, +last); i++) {
    const p = d.pageAtIndex(i), b = p.boundsForBox(1), k = Math.min(1920 / b.size.width, 1080 / b.size.height)
    const im = p.thumbnailOfSizeForBox({ width: b.size.width * k, height: b.size.height * k }, 1)
    const rep = $.NSBitmapImageRep.imageRepWithData(im.TIFFRepresentation)
    rep.representationUsingTypeProperties(3, $({ NSImageCompressionFactor: 0.86 })).writeToFileAtomically(`${to}/${String(i).padStart(4, "0")}.jpg`, true)
  }
  return String(n)
}
