"""Układ strony: wiersze, szpalty, akapity, komórki tabel i cudzysłowy odczytane ze skanu."""
from collections import namedtuple
import html
import re
import warnings

import ocr_kroj
import ocr_text
from ocr_kroj import BOLD, GAP, ITALIC, SUP, SUP_END
from ocr_obraz import detect_diagonal_split, preprocess_for_ocr


def extract_lines_from_result(res_list) -> list[tuple[float, float, str]]:
    """Wyciaga (y0, x0, tekst, x1, y1) z wyniku PaddleOCR. Bez geometrii polozenie jest rowne None."""
    return [(y0, x0, t, x1, y1) if y0 is not None else (None, None, t)
            for y0, x0, y1, x1, t in extract_lines_with_boxes(res_list)]


def group_rows(items, tolerance: float = 16.0) -> list[list]:
    """
    Laczy fragmenty (y0, x0, tekst[, x1, y1]) w wiersze ulozone od gory, a w wierszu od lewej.
    Znane wysokosci odrozniaja indeks gorny i inicjal od sasiedniego wiersza. Bez nich liczy sie odstep.
    """
    heights = sorted(it[4] - it[0] for it in items if len(it) == 5)
    typical = heights[len(heights) // 2] if heights else 0

    def belongs(row, it):
        near = min(row, key=lambda other: abs(other[1] - it[1]))
        if len(near) < 5 or len(it) < 5:
            return abs(row[0][0] - it[0]) <= tolerance
        low, tall = sorted((near[4] - near[0], it[4] - it[0]))
        overlap = min(near[4], it[4]) - max(near[0], it[0])
        level = abs(near[0] - it[0]) <= .55 * low or (
            tall <= 1.8 * typical and overlap >= (.3 if low < .7 * typical else .6) * low)
        shared = min(near[3], it[3]) - max(near[1], it[1])
        return level and shared <= .5 * min(near[3] - near[1], it[3] - it[1])

    rows: list[list] = []
    for it in sorted(items, key=lambda i: i[0]):
        row = next((r for r in reversed(rows[-3:]) if belongs(r, it)), None)
        if row is None:
            rows.append([it])
        else:
            row.append(it)
    return [sorted(row, key=lambda i: i[1]) for row in rows]


def extract_lines_with_boxes(res_list) -> list[tuple[float, float, float, float, str]]:
    """Wyciaga (y0, x0, y1, x1, tekst) z wyniku PaddleOCR 3.x lub 2.x (do wizualnej weryfikacji cudzyslowow)."""
    import numpy as np
    items: list[tuple[float, float, float, float, str]] = []
    for res in res_list:
        if res is None:
            continue
        data = res.json["res"] if hasattr(res, "json") and isinstance(res.json, dict) and "res" in res.json else res
        if isinstance(data, dict) and "rec_texts" in data:
            texts = data.get("rec_texts")
            if texts is None:
                continue
            polys = data.get("rec_polys")
            if polys is None or not len(polys):
                polys = data.get("dt_polys")
            if polys is None:
                polys = []
            for idx, txt in enumerate(texts):
                t = str(txt).replace(ocr_text.BREAK, "-").strip()
                if not t:
                    continue
                if idx < len(polys) and len(polys[idx]) > 0:
                    pts = np.asarray(polys[idx], dtype=np.float32)
                    y0, y1 = float(pts[:, 1].min()), float(pts[:, 1].max())
                    x0, x1 = float(pts[:, 0].min()), float(pts[:, 0].max())
                else:
                    y0 = x0 = y1 = x1 = None
                items.append((y0, x0, y1, x1, t))
        elif isinstance(data, list):
            for entry in data:
                if not entry or len(entry) < 2:
                    continue
                box, rec = entry[0], entry[1]
                t = str(rec[0] if isinstance(rec, (list, tuple)) else rec).replace(ocr_text.BREAK, "-").strip()
                if not t:
                    continue
                pts = np.asarray(box, dtype=np.float32)
                items.append((
                    float(pts[:, 1].min()),
                    float(pts[:, 0].min()),
                    float(pts[:, 1].max()),
                    float(pts[:, 0].max()),
                    t,
                ))
    return items


def drop_cut_column(boxes, width):
    """
    Pomiń skrawki sąsiedniej strony: co najmniej trzy krótkie wiersze ucięte krawędzią skanu, stojące
    poza kolumną tekstu. boxes to wiersze (y0, x0, y1, x1, tekst). Zwraca wiersze i liczbę pominiętych.
    """
    if any(box[0] is None for box in boxes):
        return boxes, 0
    dropped = []
    for touching in (lambda box: box[1] <= .004 * width, lambda box: box[3] >= .996 * width):
        cut = [box for box in boxes if touching(box) and box[3] - box[1] < .12 * width]
        rest = [box for box in boxes if box not in cut]
        if len(cut) >= 3 and rest and not any(
                min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1]) for a in cut for b in rest):
            dropped += cut
    return [box for box in boxes if box not in dropped], len(dropped)


def find_visual_opening_quotes_in_line(
    line_gray,
    box_offset_x: int = 0,
    box_w: int | None = None,
) -> list[float]:
    """
    Wykrywa polski dolny cudzyslow otwierajacy „ (U+201E) na wycinku wiersza skanu:
      1) Estymuje nachylenie (skrzywienie) linii bazowej wzdloz wiersza (mediana nachylen Theil-Sen)
         i prostuje wycinek — eliminuje falszywe trafienia na literach (np. 'd' w 'dotyczace')
         oraz przesuniecie linii bazowej o kilka pikseli na szerokich wierszach skanu.
      2) Izoluje dokladne pasmo x-height biezacego wiersza (odporne na ciasna interlinie przypisow).
      3) Analizuje profil kolumnowy (gorne 55% x-height puste, dolne pasmo przy/pod linia bazowa pelne),
         dzieki czemu wykrywa znak „ nawet wtedy, gdy styka sie pikselem z szeryfem nastepnej litery (np. „n).
    Zwraca liste wzglednych pozycji x (0.0..1.0 wzdloz szerokosci tuszu w ramce wiersza).
    """
    import cv2
    import numpy as np

    h, w = line_gray.shape
    if h < 10 or w < 30:
        return []

    bw0 = (line_gray < 180).astype(np.uint8)
    mid_h = h * 0.5

    # 1) Estymacja i korekta lekkiego pochylenia wiersza skanu (Theil-Sen median slope)
    n_slices = min(8, max(3, w // 90))
    slice_w = max(30, w // n_slices)
    pts_x: list[float] = []
    pts_y: list[float] = []
    for s_idx in range(n_slices):
        c0 = s_idx * slice_w
        c1 = w if s_idx == n_slices - 1 else min(w, (s_idx + 1) * slice_w)
        rp = bw0[:, c0:c1].sum(axis=1)
        mp = int(rp.max())
        if mp < 4:
            continue
        above = rp >= (0.38 * mp)
        bands = []
        in_b = False
        b0 = 0
        for r in range(h):
            if above[r] and not in_b:
                b0 = r
                in_b = True
            elif not above[r] and in_b:
                if r - b0 >= 4:
                    bands.append((b0, r - 1))
                in_b = False
        if in_b and (h - b0 >= 4):
            bands.append((b0, h - 1))
        if not bands:
            continue
        bt, bb = min(bands, key=lambda b: abs(((b[0] + b[1]) * 0.5) - mid_h))
        pts_x.append((c0 + c1) * 0.5)
        pts_y.append((bt + bb) * 0.5)

    slope = 0.0
    if len(pts_x) >= 3:
        slopes = []
        for i in range(len(pts_x)):
            for j in range(i + 1, len(pts_x)):
                dx = pts_x[j] - pts_x[i]
                if abs(dx) >= 40:
                    slopes.append((pts_y[j] - pts_y[i]) / dx)
        if slopes:
            slope = max(-0.06, min(0.06, float(np.median(slopes))))

    if abs(slope) * w >= 1.0:
        cx_mid = w * 0.5
        M = np.array([[1.0, 0.0, 0.0], [-slope, 1.0, slope * cx_mid]], dtype=np.float32)
        deskewed = cv2.warpAffine(
            line_gray,
            M,
            (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=255,
        )
    else:
        deskewed = line_gray

    bw = (deskewed < 180).astype(np.uint8)
    row_proj = bw.sum(axis=1)
    max_p = int(row_proj.max())
    if max_p < 5:
        return []

    # 2) Wyznaczenie dokladnego pasma x-height wyprostowanego wiersza
    above_thr = row_proj >= (0.38 * max_p)
    bands = []
    in_b = False
    b0 = 0
    for r in range(h):
        if above_thr[r] and not in_b:
            b0 = r
            in_b = True
        elif not above_thr[r] and in_b:
            if r - b0 >= 4:
                bands.append((b0, r - 1))
            in_b = False
    if in_b and (h - b0 >= 4):
        bands.append((b0, h - 1))
    if not bands:
        return []

    xh_top, xh_bot = min(bands, key=lambda b: abs(((b[0] + b[1]) * 0.5) - mid_h))
    xh = max(5, xh_bot - xh_top + 1)

    # 3) Analiza profilu kolumnowego w obrebie TEGO wiersza
    u_top = xh_top
    u_bot = xh_top + max(3, int(round(0.55 * xh)))
    l_top = xh_top + max(3, int(round(0.55 * xh)))
    l_bot = min(h, xh_bot + max(3, int(round(0.48 * xh))))

    upper_col = bw[u_top:u_bot, :].sum(axis=0)
    lower_col = bw[l_top:l_bot, :].sum(axis=0)
    col_ink_xh = bw[xh_top:xh_bot + 1, :].sum(axis=0) > 0

    xs_all = np.where(col_ink_xh)[0]
    if len(xs_all) < 10:
        return []
    if box_w is not None and box_w > 10:
        in_box = xs_all[(xs_all >= max(0, box_offset_x - 4)) & (xs_all <= min(w - 1, box_offset_x + box_w + 4))]
        line_x0, line_x1 = (int(in_box[0]), int(in_box[-1])) if len(in_box) >= 10 else (int(xs_all[0]), int(xs_all[-1]))
    else:
        line_x0, line_x1 = int(xs_all[0]), int(xs_all[-1])
    line_w = max(1, line_x1 - line_x0)

    low_only = (upper_col == 0) & (lower_col >= 2)
    bridge_gap = max(2, int(round(0.35 * xh)))
    xs_lo = np.where(low_only)[0]
    if len(xs_lo) == 0:
        return []

    spans = []
    s0 = s1 = int(xs_lo[0])
    for xv in xs_lo[1:]:
        xv = int(xv)
        if xv - s1 - 1 <= bridge_gap and upper_col[s1 + 1:xv].sum() == 0:
            s1 = xv
        else:
            spans.append((s0, s1 + 1))
            s0 = s1 = xv
    spans.append((s0, s1 + 1))

    found_quotes: list[float] = []
    for gx0, gx1 in spans:
        gw = gx1 - gx0
        if not (max(5, int(round(0.50 * xh))) <= gw <= max(8, int(round(1.75 * xh)))):
            continue

        sub_low = bw[l_top:l_bot, gx0:gx1]
        if int(sub_low.sum()) < max(8, int(round(0.14 * xh * xh))):
            continue

        low_rows = np.where(sub_low.any(axis=1))[0]
        if len(low_rows) == 0:
            continue
        actual_bot = l_top + int(low_rows[-1])
        actual_top = l_top + int(low_rows[0])
        if actual_bot < xh_bot:
            continue
        if (actual_bot - actual_top + 1) > max(6, int(round(0.85 * xh))):
            continue

        # Bezposrednio po prawej musi stac pelna litera (gorne 55% x-height wypelnione)
        r_end = min(w, gx1 + max(4, int(round(0.60 * xh))))
        if (upper_col[gx1:r_end] >= 2).sum() < 2:
            continue

        # Po lewej musi byc poczatek wiersza, odstep miedzywyrazowy albo nawias otwierajacy '('
        any_col = (upper_col > 0) | (lower_col >= 2)
        left_cols = np.where(any_col[:gx0])[0]
        if len(left_cols) == 0:
            left_ok = True
        else:
            left_gap = gx0 - int(left_cols[-1]) - 1
            if left_gap >= max(2, int(round(0.24 * xh))):
                left_ok = True
            else:
                lx1 = int(left_cols[-1]) + 1
                lx0 = max(0, lx1 - max(4, int(round(0.65 * xh))))
                top_ext = bw[max(0, xh_top - max(2, int(0.35 * xh))):xh_top, lx0:lx1].sum() > 0
                bot_ext = bw[xh_bot + 1:min(h, xh_bot + max(2, int(0.35 * xh)) + 1), lx0:lx1].sum() > 0
                left_ok = bool(top_ext and bot_ext)
        if not left_ok:
            continue

        rel_x = (gx0 - line_x0) / float(line_w)
        found_quotes.append(rel_x)

    return found_quotes


def _insert_opening_quote_at_rel_x(text: str, rel_x: float, max_char_idx: int | None = None) -> tuple[str, bool]:
    L = len(text)
    if L < 2:
        return text, False
    limit = L if max_char_idx is None else min(L, max_char_idx)
    candidates = []
    for m in re.finditer(r'(?:^|(?<=[\s\(\[–—„"«“])|(?<=,,))(?=[A-Za-z\u00C0-\u024F0-9])', text):
        pos = m.start()
        if pos < limit:
            candidates.append(pos)
    if not candidates:
        return text, False

    best_pos = min(candidates, key=lambda p: abs((p / float(L)) - rel_x))
    if abs((best_pos / float(L)) - rel_x) > 0.14:
        return text, False
    if best_pos > 0 and text[best_pos - 1] in '„"«“':
        # Ten cudzysłów jest już w tekście, więc brakuje innego.
        return text, False
    if best_pos >= 2 and text[best_pos - 2:best_pos] == ",,":
        return text[:best_pos - 2] + "„" + text[best_pos:], True
    return text[:best_pos] + "„" + text[best_pos:], True


def restore_visual_opening_quotes(
    img_bgr,
    box_items: list[tuple[float, float, float, float, str]],
) -> list[tuple]:
    """
    Zwraca (y0, x0, tekst, x1, y1) w kolejnosci czytania wierszy.
    Dla kazdego wiersza z niedomknietym cudzyslowem zamykajacym (" lub ” bez poprzedzajacego „)
    sprawdza wizualnie wyprostowany wycinek tego wiersza (a dla cytatow przeniesionych miedzy
    wierszami takze poprzedni wiersz w tym samym akapicie) i wstawia znak „ dokladnie
    przed wlasciwym wyrazem ze skanu.
    """
    import cv2

    if not box_items:
        return []

    if any(box[0] is None for box in box_items):
        warnings.warn("Brak geometrii OCR. Pomijam korektę wizualną i zachowuję kolejność modelu.")
        return [(None, None, box[4]) for box in box_items]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape

    sorted_items = [(y0, x0, y1, x1, t) for row in group_rows([(y0, x0, t, x1, y1) for y0, x0, y1, x1, t in box_items])
                    for y0, x0, t, x1, y1 in row]
    texts = [it[4] for it in sorted_items]

    open_depth = 0
    for idx, (y0, x0, y1, x1, _orig_t) in enumerate(sorted_items):
        t = texts[idx]
        q_positions = [m.start() for m in re.finditer(r'[„”"]', t)]
        if not q_positions:
            continue

        unmatched_close_pos: list[int] = []
        for qp in q_positions:
            ch = t[qp]
            if ch == "„":
                open_depth += 1
            elif ch == "”":
                if open_depth > 0:
                    open_depth -= 1
                else:
                    unmatched_close_pos.append(qp)
            else:
                is_after_word = (qp > 0 and bool(re.match(r'[A-Za-z\u00C0-\u024F0-9\.\!\?\)\]]', t[qp - 1])))
                is_before_word = (qp + 1 < len(t) and bool(re.match(r'[A-Za-z\u00C0-\u024F0-9]', t[qp + 1])))
                if is_before_word and not is_after_word:
                    open_depth += 1
                elif open_depth > 0:
                    open_depth -= 1
                else:
                    unmatched_close_pos.append(qp)

        if not unmatched_close_pos:
            continue

        for close_pos in unmatched_close_pos:
            cur_t = texts[idx]
            lh = max(12, int(round(y1 - y0)))
            pad_l = min(int(x0), max(16, int(round(1.6 * lh))))
            pad_top = max(3, int(round(0.20 * lh)))
            pad_bot = max(5, int(round(0.32 * lh)))
            cy0 = max(0, int(round(y0)) - pad_top)
            cy1 = min(H, int(round(y1)) + pad_bot)
            cx0 = max(0, int(round(x0)) - pad_l)
            cx1 = min(W, int(round(x1)) + 4)
            rel_close = close_pos / float(max(1, len(cur_t)))

            same_line_qs = [
                rx
                for rx in find_visual_opening_quotes_in_line(
                    gray[cy0:cy1, cx0:cx1],
                    box_offset_x=int(round(x0)) - cx0,
                    box_w=int(round(x1 - x0)),
                )
                if rx < rel_close - 0.01
            ]
            inserted = False
            if same_line_qs:
                new_t, ok = _insert_opening_quote_at_rel_x(cur_t, same_line_qs[-1], max_char_idx=close_pos)
                if ok:
                    texts[idx] = new_t
                    inserted = True

            # Jesli cytat zostal przeniesiony z poprzedniego wiersza (np. „niepew-\nnego marketingu”),
            # sprawdz wylacznie bezposrednio poprzedni wiersz (back == 1) w tym samym akapicie
            if not inserted and idx >= 1:
                py0, px0, py1, px1, _pt = sorted_items[idx - 1]
                plh = max(12, int(round(py1 - py0)))
                if (y0 - py1) <= 2.2 * max(lh, plh):
                    ppad_l = min(int(px0), max(12, int(round(1.2 * plh))))
                    pcy0 = max(0, int(round(py0)) - max(3, int(round(0.20 * plh))))
                    pcy1 = min(H, int(round(py1)) + max(5, int(round(0.32 * plh))))
                    pcx0 = max(0, int(round(px0)) - ppad_l)
                    pcx1 = min(W, int(round(px1)) + 4)
                    prev_qs = find_visual_opening_quotes_in_line(
                        gray[pcy0:pcy1, pcx0:pcx1],
                        box_offset_x=int(round(px0)) - pcx0,
                        box_w=int(round(px1 - px0)),
                    )
                    if prev_qs:
                        new_pt, ok = _insert_opening_quote_at_rel_x(texts[idx - 1], prev_qs[-1], max_char_idx=None)
                        if ok:
                            texts[idx - 1] = new_pt
                            inserted = True

    return [(y0, x0, text, x1, y1) for (y0, x0, y1, x1, _), text in zip(sorted_items, texts)]


def format_cell_lines(items):
    """Laczy rozpoznane fragmenty wewnatrz jednej komorki tabeli w czytelne wiersze."""
    if not items:
        return []
    if any(x[0] is None for x in items):
        return [x[2] for x in items]
    raw_lines = [" ".join(it[2] for it in row) for row in group_rows(items, 15.0)]

    # Polacz wyrazy dzielone myslnikiem miedzy wierszami w tej samej komorce
    merged: list[str] = []
    for ln in raw_lines:
        joined = ocr_text.join_word(merged[-1], ln) if merged else ln
        if merged and joined != merged[-1] + " " + ln:
            merged[-1] = joined
        else:
            merged.append(ln)
    return merged


def ocr_table_to_markdown(img_bgr, table_info: dict, ocr_predict_fn, hi_img_bgr=None, hi_ratio: float = 1.0) -> str:
    """
    Rozpoznaje tekst w kazdej komorce wykrytej tabeli osobno (zero zlewania kolumn i krawedzi).
    Jesli podano hi_img_bgr (render 300 DPI), wycina komorki w wysokiej rozdzielczosci dla ostrzejszych malych liter.
    Wykrywa rowniez skosny podzial komorki naglowka (np. Styl / Charakterystyka),
    odczytuje osobno oba trojkaty i renderuje go ze skosna linia SVG w HTML i EPUB.
    """
    import cv2
    import numpy as np

    img_bgr = table_info.get("aligned_image", img_bgr)
    src_img = hi_img_bgr if (hi_img_bgr is not None and hi_ratio > 1.01) else img_bgr
    ratio = hi_ratio if (hi_img_bgr is not None and hi_ratio > 1.01) else 1.0
    H, W = src_img.shape[:2]
    pad = int(round(14 * ratio))
    margin_in = max(3, int(round(3 * ratio)))
    cell_texts: dict[tuple[int, int], list[str]] = {}
    diag_cells: dict[tuple[int, int], tuple[str, list[str], list[str]]] = {}

    def ocr_crop_lines(cr) -> list[str]:
        g_c = cv2.cvtColor(cr, cv2.COLOR_BGR2GRAY)
        if (g_c < 180).mean() < 0.002:
            return []
        clean_cr = preprocess_for_ocr(cr)
        padded = cv2.copyMakeBorder(clean_cr, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        res = ocr_predict_fn(padded)
        lines = format_cell_lines(extract_lines_from_result(res))
        if not lines:
            lines = format_cell_lines(extract_lines_from_result(ocr_predict_fn(cr)))
        if not lines:
            warnings.warn("Nie odczytano niepustej komórki tabeli.")
            return ["[komórka do sprawdzenia]"]
        return lines

    for cell in table_info["cells"]:
        x0, y0, x1, y1 = cell["bbox"]
        cx0 = max(0, int(round(x0 * ratio)) + margin_in)
        cy0 = max(0, int(round(y0 * ratio)) + margin_in)
        cx1 = min(W, int(round(x1 * ratio)) - margin_in)
        cy1 = min(H, int(round(y1 * ratio)) - margin_in)
        if cx1 - cx0 < 8 or cy1 - cy0 < 8:
            warnings.warn("Za mała komórka do rozpoznania.")
            cell_texts[(cell["r"], cell["c"])] = ["[komórka do sprawdzenia]"]
            continue

        crop = src_img[cy0:cy1, cx0:cx1]

        # Sprawdz skosny podzial w lewej gornej komorce naglowka (r==0, c==0)
        diag_info = detect_diagonal_split(crop) if (cell["r"] == 0 and cell["c"] == 0) else None
        if diag_info is not None:
            kind, (_lx1, ly1, _lx2, ly2) = diag_info
            ch, cw = crop.shape[:2]
            yy, xx = np.mgrid[0:ch, 0:cw]
            line_y = ly1 + (xx / max(cw - 1, 1)) * (ly2 - ly1)

            # Zamaskuj oba trojkaty z buforem 2.5 px, aby usunac sama skosna linie z obrazu dla OCR
            upper_crop = crop.copy()
            upper_crop[yy >= line_y - 2.5] = 255
            lower_crop = crop.copy()
            lower_crop[yy <= line_y + 2.5] = 255

            top_lines = ocr_crop_lines(upper_crop)
            bot_lines = ocr_crop_lines(lower_crop)
            diag_cells[(cell["r"], cell["c"])] = (kind, top_lines, bot_lines)
            cell_texts[(cell["r"], cell["c"])] = top_lines + bot_lines
            continue

        cell_texts[(cell["r"], cell["c"])] = ocr_crop_lines(crop)

    n_rows = table_info["n_rows"]
    n_cols = table_info["n_cols"]

    if not table_info["has_merges"] and not diag_cells:
        md_rows: list[str] = []
        for r in range(n_rows):
            vals = []
            for c in range(n_cols):
                lines = cell_texts.get((r, c), [])
                txt = "<br/>".join(ln.replace("|", "\\|") for ln in lines)
                vals.append(txt if txt else " ")
            md_rows.append("| " + " | ".join(vals) + " |")
            if r == 0:
                md_rows.append("| " + " | ".join(["---"] * n_cols) + " |")
        return "\n".join(md_rows)

    # Tabela ze scalonymi komorkami lub podzialem skosnym -> poprawny XHTML <table>
    by_row: dict[int, list[dict]] = {r: [] for r in range(n_rows)}
    for cell in table_info["cells"]:
        by_row[cell["r"]].append(cell)

    html_lines = ["<table>"]
    for r in range(n_rows):
        row_cells = sorted(by_row[r], key=lambda c: c["c"])
        if not row_cells:
            continue
        html_lines.append("  <tr>")
        tag = "th" if r == 0 else "td"
        for cell in row_cells:
            attrs = ""
            if cell["colspan"] > 1:
                attrs += f' colspan="{cell["colspan"]}"'
            if cell["rowspan"] > 1:
                attrs += f' rowspan="{cell["rowspan"]}"'

            key = (cell["r"], cell["c"])
            if key in diag_cells:
                kind, top_lines, bot_lines = diag_cells[key]
                is_multi = (len(top_lines) > 1 or len(bot_lines) > 1)
                cls = "diag-cell diag-tl-br" if kind == "tl_br" else "diag-cell diag-bl-tr"
                if is_multi:
                    cls += " diag-multiline"
                max_top = max((len(s) for s in top_lines), default=4)
                max_bot = max((len(s) for s in bot_lines), default=4)
                extra_em = 1.8 if is_multi else 1.2
                min_w_em = max(10.5, min(16.0, round(max(max_top, max_bot) * 0.96 + extra_em, 1)))
                if kind == "tl_br":
                    x1s, y1s, x2s, y2s = "0", "0", "100", "100"
                else:
                    x1s, y1s, x2s, y2s = "0", "100", "100", "0"
                top_html = "<br/>".join(html.escape(ln) for ln in top_lines) if top_lines else "&#160;"
                bot_html = "<br/>".join(html.escape(ln) for ln in bot_lines) if bot_lines else "&#160;"
                svg_line = (
                    '<svg class="diag-svg" xmlns="http://www.w3.org/2000/svg" '
                    'viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">'
                    f'<line x1="{x1s}" y1="{y1s}" x2="{x2s}" y2="{y2s}" '
                    'stroke="#333" stroke-width="1.2" vector-effect="non-scaling-stroke"/>'
                    "</svg>"
                )
                html_lines.append(
                    f'    <th class="{cls}" style="min-width: {min_w_em}em;"{attrs}>'
                    f"{svg_line}"
                    f'<div class="diag-top">{top_html}</div>'
                    f'<div class="diag-bottom">{bot_html}</div>'
                    "</th>"
                )
            else:
                lines = cell_texts.get(key, [])
                inner = "<br/>".join(html.escape(ln) for ln in lines)
                html_lines.append(f"    <{tag}{attrs}>{inner}</{tag}>")
        html_lines.append("  </tr>")
    html_lines.append("</table>")
    return "\n".join(html_lines)


PAGE_NUMBER = re.compile(r"(?:[-–—]\s*)?\d{1,3}(?:\s*[-–—])?")


def find_gutter(rows, blocks):
    """
    Lewa krawedz prawej szpalty albo None. Szpalty to dwa pasy pelnych wierszy z pusta przerwa miedzy nimi.
    Spis tresci, lista pojec i wiersz rozciety przez detektor nie spelniaja tych warunkow.
    """
    items = [it for row in rows for it in row]
    left, right = min(it[1] for it in items), max(it[3] for it in items)
    span = max(1.0, right - left)

    def width(it):
        return it[3] - it[1]

    def median(values):
        return sorted(values)[len(values) // 2]

    def is_columns(lhs, rhs, gutter):
        few, many = sorted((len(lhs), len(rhs)))
        if few < 2 or many < 4 or (few < 3 and many < 8):
            return False
        for side in (lhs, rhs):
            typical = median([width(it) for it in side])
            if typical < .22 * span or typical < .55 * (max(it[3] for it in side) - min(it[1] for it in side)):
                return False
        if sum(bool(re.fullmatch(r"[\divxlcm\s.,–—-]+", it[2], re.IGNORECASE)) for it in rhs) * 2 > len(rhs):
            return False
        if sum(abs(it[1] - gutter) <= .02 * span for it in rhs) * 2 < len(rhs):
            return False
        return max(min(it[0] for it in side) for side in (lhs, rhs)) < min(max(it[0] for it in side) for side in (lhs, rhs))

    best, best_score = None, 0
    for gutter in sorted({round(it[1]) for it in items if .2 * span < it[1] - left < .85 * span}):
        score = 0
        for band in split_bands(rows, blocks, gutter):
            if band[0] == "columns":
                lhs, rhs = ([it for row in side for it in row] for side in band[1:3])
                if is_columns(lhs, rhs, gutter):
                    score += len(lhs) + len(rhs)
        if score > best_score:
            best, best_score = gutter, score
    return best


def split_bands(rows, blocks, gutter):
    """
    Dzieli strone z gory na dol na pasy ("full", wiersze, bloki) oraz
    ("columns", lewe wiersze, prawe wiersze, lewe bloki, prawe bloki).
    """
    heights = sorted(it[4] - it[0] for row in rows for it in row)
    slack = .3 * heights[len(heights) // 2]

    def side(x0, x1):
        return "left" if x1 <= gutter + slack else "right" if x0 >= gutter - slack else "full"

    elements = []
    for row in rows:
        parts = {"left": [], "right": [], "full": []}
        for it in row:
            parts[side(it[1], it[3])].append(it)
        if parts["full"]:
            elements.append((row[0][0], "full", "row", row))
        else:
            elements.extend((row[0][0], name, "row", parts[name]) for name in ("left", "right") if parts[name])
    for block in blocks:
        elements.append((block[0], side(*block[2:]) if len(block) == 4 else "full", "block", block))
    elements.sort(key=lambda e: e[0])

    bands, current = [], []

    def close():
        if not current:
            return
        pick = lambda name, kind: [e[3] for e in current if e[1] == name and e[2] == kind]
        if {"left", "right"} <= {e[1] for e in current}:
            bands.append(("columns", pick("left", "row"), pick("right", "row"),
                          pick("left", "block"), pick("right", "block")))
        else:
            add_full(current)
        current.clear()

    def add_full(group):
        if not (bands and bands[-1][0] == "full"):
            bands.append(("full", [], []))
        for e in group:
            bands[-1][1 if e[2] == "row" else 2].append(e[3])

    for element in elements:
        if element[1] == "full":
            close()
            add_full([element])
        else:
            current.append(element)
    close()
    return bands


def reading_order(items, blocks, img_h):
    """Kolejnosc czytania: lista (wiersze, bloki), po jednej pozycji na szpalte lub pas pelnej szerokosci."""
    rows = group_rows(items)
    if not rows:
        return [(rows, blocks)]
    if any(len(it) < 5 for it in items):
        # Bez szerokosci ramek wystarcza tylko wyrazna, powtarzalna przerwa miedzy poczatkami wierszy.
        coords = sorted(it[1] for it in items)
        gap, mid = max(((b - a, (a + b) / 2) for a, b in zip(coords, coords[1:])), default=(0, 0))
        lhs, rhs = [it for it in items if it[1] < mid], [it for it in items if it[1] >= mid]
        if (not blocks and gap > .22 * img_h and min(len(lhs), len(rhs)) >= max(2, .5 * max(len(lhs), len(rhs)))
                and not all(PAGE_NUMBER.fullmatch(it[2]) for it in rhs)):
            return [(group_rows(lhs), []), (group_rows(rhs), [])]
        return [(rows, blocks)]
    gutter = find_gutter(rows, blocks)
    if gutter is None:
        return [(rows, blocks)]
    streams = []
    for band in split_bands(rows, blocks, gutter):
        if band[0] == "full":
            streams.append(band[1:])
        else:
            _, lhs, rhs, left_blocks, right_blocks = band
            for side, side_blocks in ((lhs, left_blocks), (rhs, right_blocks)):
                streams.extend(reading_order([it for row in side for it in row], side_blocks, img_h))
    return streams


def is_contents_line(row):
    """Pozycja spisu tresci: numer strony po wykropkowaniu albo za szeroka przerwa."""
    if re.search(r"(?:\.{4,}|…{2,}|(?:\s\.){3,})\s*\d{1,3}$", ocr_kroj.bare(" ".join(it[2] for it in row))):
        return True
    if len(row) < 2 or len(row[-1]) < 5 or not PAGE_NUMBER.fullmatch(ocr_kroj.bare(row[-1][2])):
        return False
    return row[-1][1] - row[-2][3] > 2 * (row[-1][4] - row[-1][0])


# bold i italic to udział liter w danym kroju, od 0 do 1.
Line = namedtuple("Line", "y x text x1 y1 plain bold italic caps size")
# Rola wiersza na stronie: poziom nagłówka, wyrównanie ("center", "right"), to, czy wiersz urywa się przed marginesem,
# i to, czy po nim zawsze zaczyna się nowy (wykaz adresów, wiersz).
Role = namedtuple("Role", "level align short cut", defaults=(0, None, False, False))


def _median(values):
    values = sorted(values)
    return values[len(values) // 2] if values else 0


MARK = f"[{ocr_kroj.BOLD}-{ocr_kroj.TAIL}]*"
DASH_START = re.compile(rf"^({MARK}[-–—•])(?={MARK}[^\W\d_])")


BULLET = re.compile(rf"^({MARK})[•▪■●]\s+")
SECTION = re.compile(r"\d{1,2}(?:\.\d{1,2})+\.?\s+[^\W\d_]")


def _row_text(row):
    """Tekst wiersza z kolejnych ramek. Na styku zachodzących na siebie ramek model czyta literę dwa razy."""
    text = row[0][2]
    for a, b in zip(row, row[1:]):
        last, part = ocr_kroj.bare(a[2])[-1:], b[2]
        if len(a) == len(b) == 5 and b[1] < a[3] - 4 and last.isalpha():
            part = re.sub(rf"^({MARK}){last}{MARK}[\s{GAP}{ocr_kroj.WEAK}]+", r"\1", part)
        text += " " + part
    return text


def make_line(row, sizes):
    # Od łącznika nie zaczyna się żaden wiersz. To myślnik listy, za którym model zgubił odstęp.
    text = DASH_START.sub(r"\1 ", _row_text(row))
    plain = ocr_kroj.bare(text)
    known = len(row[0]) == 5
    # Skrót „r.” albo jedna litera źle odczytana jako mała nie zmienia tytułu w zwykły tekst.
    small, large = sum(map(str.islower, plain)), sum(map(str.isupper, plain))
    caps = large > 0 and small <= (large >= 9) and not plain.endswith(".")
    return Line(min(it[0] for it in row), row[0][1], text, max(it[3] for it in row) if known else None,
                max(it[4] for it in row) if known else None, plain, *ocr_kroj.styled_share(text), caps,
                max((sizes.get(tuple(it[:2]), 0) for it in row), default=0))


def split_wide_rows(rows):
    """Data z lewej i podpis z prawej stoją na jednej wysokości, ale nie tworzą jednego zdania."""
    if any(len(it) < 5 for row in rows for it in row):
        return rows
    span = max((row[-1][3] for row in rows), default=0) - min((row[0][1] for row in rows), default=0)
    out = []
    for row in rows:
        gaps = [k for k in range(1, len(row)) if row[k][1] - row[k - 1][3] > .2 * span]
        if len(gaps) == 1 and not is_contents_line(row) and not any(PAGE_NUMBER.fullmatch(ocr_kroj.bare(it[2])) for it in row):
            out += [row[:gaps[0]], row[gaps[0]:]]
        else:
            out.append(row)
    return out


def line_roles(lines, typical=0):
    """
    Rozpoznaj śródtytuły oraz wiersze na środku i przy prawym marginesie po ich położeniu i kroju.
    typical to wielkość zwykłego druku całej strony, bo same wiersze mogą być tylko jej pasem z tytułem.
    """
    if not lines or any(line.x1 is None for line in lines):
        return [Role() for _ in lines]
    typical = typical or _median([line.size for line in lines if line.size])
    largest = max(line.size for line in lines)
    texts = [line for line in lines if not PAGE_NUMBER.fullmatch(line.plain)]
    axis = _median([(line.x + line.x1) / 2 for line in texts])
    spread = max((line.x1 - line.x for line in texts), default=0)
    on_axis = [abs((line.x + line.x1) / 2 - axis) <= .015 * spread + 6 for line in texts]
    centered = (len(texts) >= 2 and sum(on_axis) >= .6 * len(texts)
                and max(line.x for line in texts) - min(line.x for line in texts) > 20)

    # Długie wiersze ułożone na osi strony udają kolumnę, ale ich lewy brzeg jest nierówny.
    edge = _median([line.x for line in texts])
    all_centered = (centered and sum(on_axis) >= .9 * len(texts)
                    and sum(abs(line.x - edge) > 10 for line in texts) >= .4 * len(texts))

    def large(line):
        """Poziom nagłówka złożonego większym pismem: podrozdział z numerem, tytuł rozdziału albo śródtytuł."""
        return 4 if SECTION.match(line.plain) else 2 if line.size > 1.6 * typical else 3

    def heading(line, body):
        """Poziom nagłówka dla wiersza stojącego na środku."""
        if line.caps and sum(c.isalpha() for c in line.plain) >= 4:
            # Na stronie tytułowej wersalikami bywa też drobny druk, np. nazwa wydawnictwa.
            return 0 if not body and line.size and line.size < .85 * largest else 3
        if line.size > 1.25 * typical and any(c.isalpha() for c in line.plain):
            return large(line)
        # Ostatni wyraz śródtytułu bywa rozpoznany jako zwykły.
        return 4 if line.bold > .6 else 0

    roles, loose = [], {}
    for i, line in enumerate(lines):
        near = lines[max(0, i - 12):i + 13]
        widest = max(other.x1 - other.x for other in near)
        wide = [other for other in near if other.x1 - other.x >= .8 * widest]
        # Akapity zaczynają się wcięciem, więc lewy margines wyznaczają wiersze wysunięte najdalej.
        left, right = sorted(other.x for other in wide)[len(wide) // 4], _median([other.x1 for other in wide])
        width = max(1, right - left)
        # Kolumna tekstu ma oba marginesy wspólne dla wielu wierszy. Strona tytułowa ich nie ma.
        same_right = sum(abs(other.x1 - right) <= .015 * width + 6 for other in wide)
        same_left = sum(abs(other.x - left) <= 8 for other in near)
        body = (same_right >= max(2, .6 * len(wide)) and same_left >= 2 and same_right + same_left >= 4
                and not all_centered)
        middle = (line.x + line.x1) / 2
        if not body:
            if centered and abs(middle - axis) <= .015 * spread + 6 and line in texts:
                level = heading(line, False)
                roles.append(Role(level, None if level else "center"))
            else:
                # Bez kolumny tekstu wiersz urywa się tam, gdzie zmieściłby się jeszcze następny wyraz.
                following = lines[i + 1] if i + 1 < len(lines) else None
                word = len(following.plain.split()[0]) + 1 if following and following.plain.split() else 0
                room = max(other.x1 for other in near) - line.x1
                cut = word > 0 and room > 1.2 * word * (line.x1 - line.x) / max(1, len(line.plain))
                # Zdanie, które bez znaku przestankowego biegnie dalej małą literą, to nie wykaz.
                cut = cut and not (following.plain[:1].islower() and re.search(r"[\w-]$", line.plain))
                if not all_centered:
                    loose[i] = cut
                roles.append(Role())
            continue
        short = line.x1 < right - .12 * width
        gap = min(line.x - left, right - line.x1)
        standing_out = line.bold > .6 or line.italic > .6 or line.caps or line.size > 1.25 * typical
        beside = [other for other in lines[max(0, i - 1):i + 2] if other is not line
                  and max(other.y, line.y) - min(other.y1, line.y1) < .5 * (line.y1 - line.y)]
        # Wspólna lewa krawędź z sąsiadem oznacza wcięcie całego bloku, a nie środkowanie.
        indented = line.bold <= .6 and any(abs(other.x - line.x) <= 6 for other in beside)
        if abs(middle - (left + right) / 2) <= .02 * width + 4 and gap >= (.04 if standing_out else .1) * width and not indented:
            level = heading(line, True)
            roles.append(Role(level, None if level else "center", short))
        elif line.x - left > .4 * width and abs(right - line.x1) <= .03 * width:
            roles.append(Role(0, "right", False))
        else:
            roles.append(Role(short=short))
    # Wykaz adresów albo wiersz: większość wierszy o wspólnym lewym brzegu urywa się przed czasem, więc dzielą je wszystkie.
    run = []
    for i in range(len(lines) + 1):
        if run and (i not in loose or abs(lines[i].x - lines[i - 1].x) > 12):
            if sum(loose[k] for k in run[:-1]) >= .5 * (len(run) - 1) > 0:
                for k in run[:-1]:
                    roles[k] = Role(cut=True)
            run = []
        if i in loose:
            run.append(i)
    # Tytuł przy lewym marginesie: większe pismo albo numer podrozdziału i odstęp od tekstu z obu stron.
    titled = [bool(SECTION.match(line.plain) and not re.search(r"[.,;:]$", line.plain)
                   or line.size > 1.25 * typical and sum(map(str.isalpha, line.plain)) >= 3) for line in lines]
    gaps = [b.y - a.y1 for a, b in zip(lines, lines[1:])]
    dense, start = sorted(gaps)[len(gaps) // 4] if gaps else 0, 0
    for end in range(1, len(lines) + 1):
        if end < len(lines) and titled[end] == titled[start]:
            continue
        least = dense + .3 * (lines[start].y1 - lines[start].y)
        if titled[start] and end - start <= 4 and end - start < len(lines) and (
                not start or gaps[start - 1] > least) and (end == len(lines) or gaps[end - 1] > least):
            for k in range(start, end):
                if not (roles[k].level or roles[k].align):
                    roles[k] = Role(large(lines[k]))
        start = end
    for i, (line, role) in enumerate(zip(lines, roles)):
        if role.level or role.align or line.bold < 1:
            continue
        height = line.y1 - line.y
        following = lines[i + 1] if i + 1 < len(lines) else None
        if following and roles[i + 1].level and following.bold > .6 and following.y - line.y1 < .9 * height:
            # Pierwszy wiersz długiego śródtytułu wypełnia całą szerokość.
            roles[i] = Role(roles[i + 1].level)
        elif role.short and not re.search(r"[.:,;]\W*$", line.plain) and not (
                following and following.bold == 1 and following.y - line.y1 < .9 * height):
            before = lines[i - 1] if i else None
            if not before or re.search(r"[.!?:…]\W*$", before.plain) or line.y - before.y1 > .5 * height:
                roles[i] = Role(3 if line.caps else 4)
    return roles


def _centered_block(lines, roles, i):
    """Kolejne wiersze o tym samym wyrównaniu co wiersz i, bez większego odstępu między nimi."""
    first = last = i
    while first and roles[first - 1].align == roles[i].align and lines[first].y - lines[first - 1].y1 < .9 * (lines[i].y1 - lines[i].y):
        first -= 1
    while (last + 1 < len(lines) and roles[last + 1].align == roles[i].align
           and lines[last + 1].y - lines[last].y1 < .9 * (lines[i].y1 - lines[i].y)):
        last += 1
    return lines[first:last + 1]


def assemble_page_markdown(items: list[tuple], img_h: int, table_blocks: list[tuple] | None = None,
                           sizes: dict | None = None) -> str:
    """
    Sklada akapity tekstu, tabele i przypisy w kolejnosci czytania.
    items: (y0, x0, tekst) albo (y0, x0, tekst, x1, y1); table_blocks: (y0, markdown) albo (y0, markdown, x0, x1).
    sizes: wielkosc pisma wierszy wedlug ich polozenia (y0, x0).
    """
    table_blocks = sorted(table_blocks or [], key=lambda tb: tb[0])

    if any(x[0] is None for x in items):
        return "\n\n".join([x[2] for x in items] + [block[1] for block in table_blocks])
    note_y = min((block[0] for block in table_blocks if "footnote-sep" in block[1]), default=None)
    body = [it for it in items if note_y is None or it[0] <= note_y]
    note_rows = group_rows([it for it in items if note_y is not None and it[0] > note_y])
    # Usuwamy tylko odizolowane numery stron. Tresc dolnej strefy jest chroniona.
    body = [it for it in body if not (PAGE_NUMBER.fullmatch(ocr_kroj.bare(it[2])) and (
        it[0] < .10 * img_h or (note_y is None and it[0] > .93 * img_h)))]
    if len(note_rows) > 1 and len(note_rows[-1]) == 1 and PAGE_NUMBER.fullmatch(ocr_kroj.bare(note_rows[-1][0][2])):
        # Numer strony pod przypisami stoi poza ich lewym marginesem albo w wiekszym odstepie.
        last, above = note_rows[-1][0], note_rows[:-1]
        starts = [row[0][0] for row in above]
        pitch = min((b - a for a, b in zip(starts, starts[1:])), default=.016 * img_h)
        if last[1] - min(row[0][1] for row in above) > 22 or last[0] - starts[-1] > 1.8 * pitch:
            note_rows.pop()
    if not body and not table_blocks:
        body = items
    streams = reading_order(body, [b for b in table_blocks if note_y is None or b[0] < note_y], img_h)
    if note_y is not None:
        streams.append((note_rows, [b for b in table_blocks if b[0] >= note_y]))

    typical = _median([size for it in body if (size := (sizes or {}).get(tuple(it[:2])))])
    blocks: list[str] = []
    cur_para = ""
    para_lines: list[bool] = []  # czy kolejne wiersze biezacego akapitu sa wciete
    item_x = None                # lewa krawedz pozycji listy, ktorej wiersze moga miec wiszace wciecie
    open_block = None            # (rodzaj, dolna krawedz) naglowka lub bloku, ktory moze miec ciag dalszy
    in_footnotes = False
    edge_y = {min((it[0] for it in body), default=None), max((it[0] for it in body), default=None) if note_y is None else None}

    def format_footnote_para(text: str) -> str:
        t = text.strip()
        raised = re.match(rf"([{BOLD}{ITALIC}]*){SUP}([^{SUP_END}]*){SUP_END}[.)]?[\s{GAP}]*(.*)$", t)
        if raised:
            number, rest = raised[2], raised[1] + raised[3]
            number = number if number.isdigit() else "?"
        else:
            m = re.match(rf"^([{BOLD}{ITALIC}]*)(\d{{1,3}})(?:[.)]?\s+|[.)]?{GAP}|(?=[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]))(.+)$", t)
            number, rest = (m[2], m[1] + m[3]) if m else (None, t)
        mark = f"<sup>{html.escape(number)}</sup> " if number else ""
        return f'<p class="footnote">{mark}{html.escape(rest, quote=False)}</p>'

    def flush_para():
        nonlocal cur_para, item_x
        item_x = None
        if cur_para:
            blocks.append(format_footnote_para(cur_para) if in_footnotes else BULLET.sub(r"- \1", cur_para.strip()))
            cur_para = ""
        para_lines.clear()

    for rows, stream_blocks in streams:
        rows = rows if in_footnotes else split_wide_rows(rows)
        lines = [make_line(row, sizes or {}) for row in rows]
        roles = line_roles(lines, typical)
        steps = [b.y - a.y for a, b in zip(lines, lines[1:]) if b.y > a.y + 5]
        pitch = _median(steps) if len(steps) >= 3 else None
        events = [(line.y, 0, i) for i, line in enumerate(lines)] + [(b[0], 1, b[1]) for b in stream_blocks]
        for _y, is_block, payload in sorted(events, key=lambda e: e[:2]):
            if is_block:
                flush_para()
                open_block = None
                blocks.append(payload)
                in_footnotes = in_footnotes or "footnote-sep" in payload
                continue

            i = payload
            y, x, line_txt, x1, y1, plain, *_ = line = lines[i]
            role = roles[i]
            near = lines[max(0, i - 8):i + 9]
            # Pojedynczy wysunięty wiersz, np. adres nad tekstem, nie wyznacza marginesu.
            margin = min((a.x for a in near if any(b is not a and abs(a.x - b.x) <= 12 for b in near)),
                         default=min(other.x for other in near))
            previous = lines[i - 1] if i else None
            before, open_block = open_block, None
            # Samodzielna strzalka pionowa (↓ / ↑ / ↕) zawsze jako osobny wiersz
            if plain in ("↓", "↑", "↕"):
                flush_para()
                blocks.append(plain)
                continue

            # W sekcji przypisow dolnych (pod kreska) kazdy kolejny przypis zaczyna nowy mniejszy akapit
            if in_footnotes:
                if cur_para and (x - margin > 22.0 or re.match(rf"[{BOLD}{ITALIC}]*{SUP}", line_txt)
                                 or re.match(r"^\d{1,3}(?:[.)]?\s+[A-ZĄĆĘŁŃÓŚŹŻ„\"]|[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż])", plain)):
                    flush_para()
                cur_para = ocr_text.join_word(cur_para, line_txt) if cur_para else line_txt
                continue

            if len(rows[i]) == 1 and y in edge_y and PAGE_NUMBER.fullmatch(plain):
                # Numer strony. Liczba przy lewym marginesie, bez odstepu od tresci, moze byc koncem akapitu.
                # O niej rozstrzygnie dopiero numeracja calej ksiazki.
                flush_para()
                other = lines[i - 1] if i else lines[1] if len(lines) > 1 else None
                if not (pitch and other and (abs(y - other.y) > 1.5 * pitch or x - margin > 40)):
                    blocks.append(plain)
                continue

            # Podpis tabeli, rysunku lub zrodlo (rowniez z dwukropkiem, np. Zródio:, Źródło:) zawsze jako osobny akapit
            inside = plain[:1].islower() and re.search(r"[\w,-]$", ocr_kroj.bare(cur_para))
            if not role.level and not inside and re.match(r"^(?:Tabela|Tabl\.|Rys\.|[ŹŻZ]r[óo]d[łli1][oa])(?:\s|:)", plain, re.IGNORECASE):
                flush_para()
                blocks.append(f"**{plain}**" if re.match(r"^(Tabela|Rys\.)\s", plain) else line_txt)
                continue

            part = re.match(r"^(CZĘŚĆ|ROZDZIAŁ)\b", plain)
            level = 2 if part else role.level or (3 if line.caps else 0)
            close = before is not None and y1 is not None and y - before[1] < .9 * (y1 - y)
            # Podtytuł innej wielkości to osobny nagłówek.
            level_size = close and previous and line.size and previous.size
            same_size = not level_size or max(line.size, previous.size) <= 1.12 * min(line.size, previous.size)
            if (level > 2 or level and not line.caps) and close and same_size and before[0] == level and not re.search(r"[.!?:]\W*$", blocks[-1]):
                blocks[-1] = ocr_text.join_word(blocks[-1], line_txt)
                open_block = level, y1
                continue
            if role.level or line.caps and not role.align and len(plain) >= 6:
                flush_para()
                line_txt = re.sub(rf"^([{BOLD}{ITALIC}]*)[•·*]\s*", r"\1", line_txt)
                if SECTION.match(plain):
                    # Tuż za numerem model gubi wielkość litery.
                    line_txt = re.sub(r"[^\W\d_]", lambda m: m[0].upper(), line_txt, count=1)
                blocks.append(f"{'#' * level} {line_txt}")
                open_block = None if part else (level, y1)
                continue
            current = ocr_kroj.bare(cur_para)
            if role.align:
                text = ocr_kroj.even_bold(html.escape(line_txt, quote=False))
                if role.align == "center" and current.endswith("-") and plain[:1].islower():
                    # Pierwsze wiersze bloku na srodku wypelnily cala szerokosc i wygladaly jak akapit.
                    text = ocr_text.join_word(html.escape(cur_para, quote=False), text)
                    cur_para = ""
                flush_para()
                if close and before[0] == role.align:
                    joined = blocks[-1][:-4]
                    # Dlugi tekst na srodku plynie dalej, a krotkie wiersze zachowuja podzial.
                    # Wiersz płynie, jeśli następny wyraz już by się w nim nie zmieścił.
                    word = (line.x1 - line.x) * (len(line.plain.split()[0]) + 1) / max(1, len(line.plain))
                    block = _centered_block(lines, roles, i)
                    flows = (len(block) > 3 and previous.x1 - previous.x + word
                             > .97 * max(other.x1 - other.x for other in block))
                    blocks[-1] = (ocr_text.join_word(joined, text) if flows or previous.plain.endswith("-")
                                  else f"{joined}<br/>{text}") + "</p>"
                else:
                    blocks.append(f'<p class="{role.align}">{text}</p>')
                open_block = role.align, y1
                continue

            indented = x - margin > 26.0
            ended = bool(re.search(r"[.!?:;…][”»)]?$", current))
            if not previous:
                # Poczatek szpalty kontynuuje akapit, jesli zdanie jeszcze trwa.
                is_new_para = indented or ended
            elif indented:
                # Kolejne wiersze bloku wcietego w calosci (cytat) tworza jeden akapit.
                right = max((other.x1 for other in near), default=0) if x1 is not None else 0
                short = x1 is not None and previous.x1 < right - .2 * (right - margin)
                # Kropka na końcu pełnego wiersza zamyka akapit tylko wtedy, gdy blok nie ma jeszcze drugiego wiersza.
                is_new_para = x - previous.x > 13.0 or short or ended and not (len(para_lines) >= 2 and all(para_lines))
            else:
                is_new_para = ended and len(para_lines) >= 2 and all(para_lines)
            lower = re.match(r"\W*[a-ząćęłńóśźż]", plain)
            if current.endswith("-") and lower:
                is_new_para = False
            elif previous and (ended or not lower):
                # Wiersz urwany przed prawym marginesem albo wyrazny odstep zamyka akapit.
                is_new_para = is_new_para or roles[i - 1].short or bool(
                    pitch and y - previous.y > (1.25 if ended and not lower else 1.5) * pitch)
            if previous and x1 is not None and not (current.endswith("-") and lower):
                if x >= previous.x1 or x1 <= previous.x or roles[i - 1].cut:
                    # Wiersz bez wspólnego zakresu z poprzednim to osobny podpis.
                    is_new_para = True
                elif (max(x1 - x, previous.x1 - previous.x) < .3 * max(other.x1 - other.x for other in lines)
                      and abs(x + x1 - previous.x - previous.x1) <= 24 and abs(x - previous.x) > 12 and not ended):
                    # Podpis pod zdjęciem: krótkie wiersze o wspólnym środku.
                    is_new_para = False
            if item_x is not None and 8 < x - item_x < 90 and not (ended and roles[i - 1].short):
                is_new_para = False
            listed = re.match(r"^([•\-–—]|\d{1,2}[.)]|[a-z]\))\s+", plain)
            if ended and re.match(r"\{\d{1,4}\}\s", plain):
                # Numer ustępu w klamrach.
                is_new_para = True
            if listed:
                # Myslnik otwiera pozycje listy lub kwestie, ale moze tez byc wtraceniem w srodku zdania.
                following = lines[i + 1].plain if i + 1 < len(lines) else ""
                aside = (re.match(r"[-–—]\s+[a-ząćęłńóśźż]", plain) and not indented and not ended
                         and not re.match(r"[-–—•]\s", current) and not re.match(r"[-–—•]\s", following))
                # Kwestia zaczęta wcięciem ma dalszy ciąg przy lewym marginesie, więc pauza stoi w jej środku.
                inside = (re.match("[-–—]", plain) and para_lines[:1] == [True] and not indented and not roles[i - 1].short)
                is_new_para = (is_new_para or not aside) and not inside

            if cur_para and is_new_para:
                flush_para()
            if listed and not cur_para:
                item_x = x
            cur_para = ocr_text.join_word(cur_para, line_txt) if cur_para else line_txt
            para_lines.append(indented)
            if is_contents_line(rows[i]):
                flush_para()

    flush_para()
    return "\n\n".join(blocks)
