use std::collections::BTreeMap;

/// Minimal glyphless TrueType font generator for invisible searchable PDF text layers.
///
/// Assigns GID 0 to `.notdef` and GID 1..=K to each unique BMP/Unicode character used
/// on the page, with uniform advance width 1000, ascent 1000, descent 0, and one
/// zero-area outline per glyph (invisible rendering mode `3 Tr` is used in the PDF content stream).
/// The outline has no ink but spans the full 1000 x 1000 box: PDFium (Chrome) takes the height of
/// search highlights and text selection from it, and gives empty glyphs no height at all.
pub struct GlyphlessFont {
    pub ttf_bytes: Vec<u8>,
    pub char_to_gid: BTreeMap<char, u16>,
    pub gid_to_char: Vec<char>,
}

fn push_u16(buf: &mut Vec<u8>, val: u16) {
    buf.extend_from_slice(&val.to_be_bytes());
}

fn push_i16(buf: &mut Vec<u8>, val: i16) {
    buf.extend_from_slice(&val.to_be_bytes());
}

fn push_u32(buf: &mut Vec<u8>, val: u32) {
    buf.extend_from_slice(&val.to_be_bytes());
}

fn push_i32(buf: &mut Vec<u8>, val: i32) {
    buf.extend_from_slice(&val.to_be_bytes());
}

fn table_checksum(data: &[u8]) -> u32 {
    let mut sum = 0u32;
    let mut chunks = data.chunks_exact(4);
    for c in &mut chunks {
        sum = sum.wrapping_add(u32::from_be_bytes([c[0], c[1], c[2], c[3]]));
    }
    let rem = chunks.remainder();
    if !rem.is_empty() {
        let mut last = [0u8; 4];
        last[..rem.len()].copy_from_slice(rem);
        sum = sum.wrapping_add(u32::from_be_bytes(last));
    }
    sum
}

fn build_cmap_format4(bmp_pairs: &[(u16, u16)]) -> Vec<u8> {
    // One segment per codepoint + terminal 0xFFFF segment.
    let seg_count = (bmp_pairs.len() + 1) as u16;
    let seg_count_x2 = seg_count * 2;
    let mut search_range = 2u16;
    let mut entry_selector = 0u16;
    while (search_range * 2) <= seg_count_x2 {
        search_range *= 2;
        entry_selector += 1;
    }
    let range_shift = seg_count_x2 - search_range;

    let mut sub = Vec::new();
    push_u16(&mut sub, 4); // format
    let length = 16u16 + seg_count * 8;
    push_u16(&mut sub, length);
    push_u16(&mut sub, 0); // language
    push_u16(&mut sub, seg_count_x2);
    push_u16(&mut sub, search_range);
    push_u16(&mut sub, entry_selector);
    push_u16(&mut sub, range_shift);

    // endCode
    for &(cp, _) in bmp_pairs {
        push_u16(&mut sub, cp);
    }
    push_u16(&mut sub, 0xFFFF);

    // reservedPad
    push_u16(&mut sub, 0);

    // startCode
    for &(cp, _) in bmp_pairs {
        push_u16(&mut sub, cp);
    }
    push_u16(&mut sub, 0xFFFF);

    // idDelta
    for &(cp, gid) in bmp_pairs {
        let delta = gid.wrapping_sub(cp) as i16;
        push_i16(&mut sub, delta);
    }
    push_i16(&mut sub, 1);

    // idRangeOffset (all 0)
    for _ in 0..seg_count {
        push_u16(&mut sub, 0);
    }

    let mut cmap = Vec::new();
    push_u16(&mut cmap, 0); // version
    push_u16(&mut cmap, 1); // numTables
    // Encoding record: Platform 3 (Windows), Encoding 1 (Unicode BMP)
    push_u16(&mut cmap, 3);
    push_u16(&mut cmap, 1);
    push_u32(&mut cmap, 12);
    cmap.extend_from_slice(&sub);
    cmap
}

fn build_name_table(font_name: &str) -> Vec<u8> {
    let entries: &[(u16, &str)] = &[
        (1, font_name),
        (2, "Regular"),
        (3, font_name),
        (4, font_name),
        (5, "Version 1.0"),
        (6, font_name),
    ];
    let mut str_data = Vec::new();
    let mut records = Vec::new();
    for &(name_id, text) in entries {
        let offset = str_data.len() as u16;
        for unit in text.encode_utf16() {
            push_u16(&mut str_data, unit);
        }
        let length = (str_data.len() as u16) - offset;
        records.push((name_id, length, offset));
    }

    let mut name = Vec::new();
    push_u16(&mut name, 0); // format
    push_u16(&mut name, records.len() as u16);
    push_u16(&mut name, (6 + records.len() * 12) as u16);
    for (name_id, length, offset) in records {
        push_u16(&mut name, 3); // Windows
        push_u16(&mut name, 1); // Unicode BMP
        push_u16(&mut name, 0x0409); // en-US
        push_u16(&mut name, name_id);
        push_u16(&mut name, length);
        push_u16(&mut name, offset);
    }
    name.extend_from_slice(&str_data);
    name
}

/// Builds a minimal valid TrueType font covering all given Unicode scalar values.
pub fn build_glyphless_font(chars: impl IntoIterator<Item = char>) -> GlyphlessFont {
    let mut char_to_gid = BTreeMap::new();
    let mut gid_to_char = Vec::new();
    let mut bmp_pairs = Vec::new();

    for ch in chars {
        if char_to_gid.contains_key(&ch) {
            continue;
        }
        let gid = (gid_to_char.len() + 1) as u16;
        if gid == u16::MAX {
            break;
        }
        char_to_gid.insert(ch, gid);
        gid_to_char.push(ch);
        if (ch as u32) < 0xFFFF {
            bmp_pairs.push((ch as u16, gid));
        }
    }
    bmp_pairs.sort_by_key(|&(cp, _)| cp);

    let num_glyphs = (gid_to_char.len() + 1) as u16;

    // head (54 bytes)
    let mut head = Vec::with_capacity(54);
    push_u32(&mut head, 0x0001_0000); // major/minor
    push_u32(&mut head, 0x0001_0000); // fontRevision
    push_u32(&mut head, 0); // checkSumAdjustment (patched later)
    push_u32(&mut head, 0x5F0F_3CF5); // magicNumber
    push_u16(&mut head, 0x000B); // flags
    push_u16(&mut head, 1000); // unitsPerEm
    head.extend_from_slice(&0i64.to_be_bytes()); // created
    head.extend_from_slice(&0i64.to_be_bytes()); // modified
    push_i16(&mut head, 0); // xMin
    push_i16(&mut head, 0); // yMin
    push_i16(&mut head, 1000); // xMax
    push_i16(&mut head, 1000); // yMax
    push_u16(&mut head, 0); // macStyle
    push_u16(&mut head, 8); // lowestRecPPEM
    push_i16(&mut head, 2); // fontDirectionHint
    push_i16(&mut head, 1); // indexToLocFormat (long)
    push_i16(&mut head, 0); // glyphDataFormat

    // hhea (36 bytes)
    let mut hhea = Vec::with_capacity(36);
    push_u32(&mut hhea, 0x0001_0000);
    push_i16(&mut hhea, 1000); // ascender
    push_i16(&mut hhea, 0); // descender
    push_i16(&mut hhea, 0); // lineGap
    push_u16(&mut hhea, 1000); // advanceWidthMax
    push_i16(&mut hhea, 0); // minLeftSideBearing
    push_i16(&mut hhea, 0); // minRightSideBearing
    push_i16(&mut hhea, 1000); // xMaxExtent
    push_i16(&mut hhea, 1); // caretSlopeRise
    push_i16(&mut hhea, 0); // caretSlopeRun
    push_i16(&mut hhea, 0); // caretOffset
    for _ in 0..4 {
        push_i16(&mut hhea, 0);
    }
    push_i16(&mut hhea, 0); // metricDataFormat
    push_u16(&mut hhea, num_glyphs); // numberOfHMetrics

    // maxp v1.0 (32 bytes)
    let mut maxp = Vec::with_capacity(32);
    push_u32(&mut maxp, 0x0001_0000);
    push_u16(&mut maxp, num_glyphs);
    push_u16(&mut maxp, 2); // maxPoints
    push_u16(&mut maxp, 1); // maxContours
    push_u16(&mut maxp, 0); // maxCompositePoints
    push_u16(&mut maxp, 0); // maxCompositeContours
    push_u16(&mut maxp, 1); // maxZones
    for _ in 0..8 {
        push_u16(&mut maxp, 0);
    }

    // hmtx (advanceWidth=1000, lsb=0 for all glyphs)
    let mut hmtx = Vec::with_capacity(num_glyphs as usize * 4);
    for _ in 0..num_glyphs {
        push_u16(&mut hmtx, 1000);
        push_i16(&mut hmtx, 0);
    }

    // OS/2 v3 (96 bytes)
    let mut os2 = Vec::with_capacity(96);
    push_u16(&mut os2, 3); // version
    push_i16(&mut os2, 1000); // xAvgCharWidth
    push_u16(&mut os2, 400); // usWeightClass
    push_u16(&mut os2, 5); // usWidthClass
    push_u16(&mut os2, 0); // fsType
    push_i16(&mut os2, 650); // ySubscriptXSize
    push_i16(&mut os2, 600); // ySubscriptYSize
    push_i16(&mut os2, 0); // ySubscriptXOffset
    push_i16(&mut os2, 75); // ySubscriptYOffset
    push_i16(&mut os2, 650); // ySuperscriptXSize
    push_i16(&mut os2, 600); // ySuperscriptYSize
    push_i16(&mut os2, 0); // ySuperscriptXOffset
    push_i16(&mut os2, 350); // ySuperscriptYOffset
    push_i16(&mut os2, 50); // yStrikeoutSize
    push_i16(&mut os2, 300); // yStrikeoutPosition
    push_i16(&mut os2, 0); // sFamilyClass
    os2.extend_from_slice(&[0u8; 10]); // panose
    for _ in 0..4 {
        push_u32(&mut os2, 0); // ulUnicodeRange
    }
    os2.extend_from_slice(b"PSHT"); // achVendID
    push_u16(&mut os2, 0x0040); // fsSelection (REGULAR)
    push_u16(&mut os2, 0x0020); // usFirstCharIndex
    push_u16(&mut os2, 0xFFFF); // usLastCharIndex
    push_i16(&mut os2, 1000); // sTypoAscender
    push_i16(&mut os2, 0); // sTypoDescender
    push_i16(&mut os2, 0); // sTypoLineGap
    push_u16(&mut os2, 1000); // usWinAscent
    push_u16(&mut os2, 0); // usWinDescent
    push_u32(&mut os2, 1); // ulCodePageRange1
    push_u32(&mut os2, 0); // ulCodePageRange2
    push_i16(&mut os2, 500); // sxHeight
    push_i16(&mut os2, 700); // sCapHeight
    push_u16(&mut os2, 0); // usDefaultChar
    push_u16(&mut os2, 0x0020); // usBreakChar
    push_u16(&mut os2, 1); // usMaxContext

    // post v3.0 (32 bytes)
    let mut post = Vec::with_capacity(32);
    push_u32(&mut post, 0x0003_0000);
    push_i32(&mut post, 0); // italicAngle
    push_i16(&mut post, 0); // underlinePosition
    push_i16(&mut post, 50); // underlineThickness
    push_u32(&mut post, 1); // isFixedPitch
    for _ in 0..4 {
        push_u32(&mut post, 0);
    }

    // One contour from (0, 0) to (1000, 1000) and back: full-size box, zero area.
    let mut glyph = Vec::with_capacity(20);
    push_i16(&mut glyph, 1); // numberOfContours
    push_i16(&mut glyph, 0); // xMin
    push_i16(&mut glyph, 0); // yMin
    push_i16(&mut glyph, 1000); // xMax
    push_i16(&mut glyph, 1000); // yMax
    push_u16(&mut glyph, 1); // endPtsOfContours[0]
    push_u16(&mut glyph, 0); // instructionLength
    glyph.extend_from_slice(&[0x31, 0x01]); // on-curve at the origin, then on-curve with i16 deltas
    push_i16(&mut glyph, 1000); // x delta
    push_i16(&mut glyph, 1000); // y delta

    let glyf = glyph.repeat(num_glyphs as usize);
    let mut loca = Vec::with_capacity((num_glyphs as usize + 1) * 4);
    for gid in 0..=u32::from(num_glyphs) {
        push_u32(&mut loca, gid * glyph.len() as u32);
    }

    let cmap = build_cmap_format4(&bmp_pairs);
    let name = build_name_table("PandaShotInvisible");

    // Table directory must be sorted strictly by 4-byte ASCII tag.
    let mut tables: Vec<(&[u8; 4], Vec<u8>)> = vec![
        (b"OS/2", os2),
        (b"cmap", cmap),
        (b"glyf", glyf),
        (b"head", head),
        (b"hhea", hhea),
        (b"hmtx", hmtx),
        (b"loca", loca),
        (b"maxp", maxp),
        (b"name", name),
        (b"post", post),
    ];
    tables.sort_by_key(|(tag, _)| *tag);

    let num_tables = tables.len() as u16;
    let mut search_range = 16u16;
    let mut entry_selector = 0u16;
    while (search_range * 2) <= num_tables * 16 {
        search_range *= 2;
        entry_selector += 1;
    }
    let range_shift = num_tables * 16 - search_range;

    let header_len = 12 + tables.len() * 16;
    let mut ttf = Vec::new();
    push_u32(&mut ttf, 0x0001_0000);
    push_u16(&mut ttf, num_tables);
    push_u16(&mut ttf, search_range);
    push_u16(&mut ttf, entry_selector);
    push_u16(&mut ttf, range_shift);

    let mut cur_offset = header_len;
    let mut head_offset = 0usize;
    let mut body = Vec::new();
    for (tag, data) in &tables {
        let len = data.len();
        let sum = table_checksum(data);
        ttf.extend_from_slice(*tag);
        push_u32(&mut ttf, sum);
        push_u32(&mut ttf, cur_offset as u32);
        push_u32(&mut ttf, len as u32);
        if *tag == b"head" {
            head_offset = cur_offset;
        }
        body.extend_from_slice(data);
        while body.len() % 4 != 0 {
            body.push(0);
        }
        cur_offset = header_len + body.len();
    }
    ttf.extend_from_slice(&body);

    let whole_sum = table_checksum(&ttf);
    let adj = 0xB1B0_AFBAu32.wrapping_sub(whole_sum);
    ttf[head_offset + 8..head_offset + 12].copy_from_slice(&adj.to_be_bytes());

    GlyphlessFont {
        ttf_bytes: ttf,
        char_to_gid,
        gid_to_char,
    }
}

/// Builds a PDF `/ToUnicode` CMap mapping each assigned GID to UTF-16BE.
pub fn build_to_unicode_cmap(gid_to_char: &[char]) -> Vec<u8> {
    let mut s = String::from(
        "/CIDInit /ProcSet findresource begin\n\
         12 dict begin\n\
         begincmap\n\
         /CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n\
         /CMapName /PandaShotInvisible-UCS def\n\
         /CMapType 2 def\n\
         1 begincodespacerange\n\
         <0000> <FFFF>\n\
         endcodespacerange\n",
    );

    let mut utf16_buf = [0u16; 2];
    for (chunk_idx, chunk) in gid_to_char.chunks(100).enumerate() {
        let base_gid = chunk_idx * 100 + 1;
        s.push_str(&format!("{} beginbfchar\n", chunk.len()));
        for (i, &ch) in chunk.iter().enumerate() {
            let gid = (base_gid + i) as u16;
            let units = ch.encode_utf16(&mut utf16_buf);
            let mut hex = String::new();
            for &u in units.iter() {
                hex.push_str(&format!("{u:04X}"));
            }
            s.push_str(&format!("<{gid:04X}> <{hex}>\n"));
        }
        s.push_str("endbfchar\n");
    }

    s.push_str(
        "endcmap\n\
         CMapName currentdict /CMap defineresource pop\n\
         end\n\
         end\n",
    );
    s.into_bytes()
}
