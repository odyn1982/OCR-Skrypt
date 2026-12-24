"""Obraz strony: prostowanie, tabele, kreski przypisów, strzałki i ocena widocznej treści."""
import math


def preprocess_for_ocr(img_bgr):
    """
    Delikatna poprawa ostrosci skanu przed OCR (bez zlewania cienkich liter l/ł/t/i):
      - usuwa wylacznie izolowane 1-2 px kropki kurzu (z dala od liter),
      - lekko podbija kontrast krawedzi (unsharp mask), zeby PP-OCR wyrazniej widzial szeryfy i kreski.
    """
    import cv2
    import numpy as np

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    # 1) Delikatne wyostrzenie krawedzi czcionki (szczegolnie pomocne dla malych przypisow 8pt)
    blur = cv2.GaussianBlur(gray, (0, 0), sigmaX=0.85)
    sharp = cv2.addWeighted(gray, 1.32, blur, -0.32, 0)

    # 2) Usun jedynie pojedyncze izolowane piksele szumu (area <= 2, bez sasiadow w promieniu 3px)
    bw = (sharp < 185).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    H, W = gray.shape
    cleaned = sharp.copy()
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area > 2:
            continue
        x = int(stats[i, cv2.CC_STAT_LEFT])
        y = int(stats[i, cv2.CC_STAT_TOP])
        w = int(stats[i, cv2.CC_STAT_WIDTH])
        h = int(stats[i, cv2.CC_STAT_HEIGHT])
        # Sprawdz czy w otoczeniu +-3 px sa inne ciemne piksele (np. kropka nad i/ż lub koncowka ł)
        roi = bw[max(0, y - 3):min(H, y + h + 3), max(0, x - 3):min(W, x + w + 3)]
        if int(roi.sum()) <= area:
            cleaned[y:y + h, x:x + w] = 255

    return cv2.cvtColor(cleaned, cv2.COLOR_GRAY2BGR)


def has_visible_content(gray):
    """
    Odroznia tresc od brudu na stronie, z ktorej model nie odczytal tekstu. Pomija pas przy krawedzi,
    waski cien lub czarny brzeg skanu oraz drobiny. Progi zaleza od wysokosci strony (30 cm ~ 2500 px).
    """
    import cv2
    import numpy as np

    height, width = gray.shape
    margin = max(4, round(0.03 * min(height, width)))
    bw = (gray[margin:height - margin, margin:width - margin] < 180).astype(np.uint8)
    if not bw.size:
        return False
    h, w = bw.shape
    _, _, stats, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    sizes = []
    for x, y, cw, ch, _area in stats[1:]:
        on_side = (x == 0 or x + cw == w) and cw <= 0.06 * width
        on_top = (y == 0 or y + ch == h) and ch <= 0.06 * height
        if not (on_side or on_top):
            sizes.append(max(cw, ch))
    # Jeden wiekszy ksztalt (ponad 3,5 mm) albo kilka wielkosci liter.
    return any(v >= 0.012 * height for v in sizes) or sum(v >= 0.003 * height for v in sizes) >= 5


def grid_angle(img):
    import cv2
    import numpy as np
    # Tylko przy silnych, zgodnych liniach siatki. Zostaw margines na obrót.
    h, w = img.shape[:2]
    edges = cv2.Canny(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 60, 170)
    segments = cv2.HoughLinesP(edges, 1, np.pi / 720, 65, minLineLength=max(50, w // 5), maxLineGap=8)
    if segments is None or not segments.size:
        return 0.0
    angles = [((math.degrees(math.atan2(y2-y1, x2-x1)) + 45) % 90 - 45)
              for x1, y1, x2, y2 in segments.reshape(-1, 4)]
    angle = float(np.median(angles))
    # Jedna gruba kreska daje kilka odcinkow. Licz rozne linie, czyli rozne odleglosci od poczatku ukladu.
    lines = set()
    for x1, y1, x2, y2 in segments.reshape(-1, 4):
        flat = abs(x2 - x1) >= abs(y2 - y1)
        across = math.radians(angle + (90 if flat else 0))
        offset = math.cos(across) * (x1 + x2) / 2 + math.sin(across) * (y1 + y2) / 2
        if not any(kind == flat and abs(offset - other) <= 12 for kind, other in lines):
            lines.add((flat, offset))
    if len(lines) < 3 or not 0.4 <= abs(angle) <= 8 or np.median(np.abs(np.array(angles) - angle)) > 1:
        return 0.0
    return angle


def text_angle(gray):
    """
    Pochylenie wierszy tekstu w stopniach (dodatnie = wiersze opadaja w prawo) albo None, gdy strona
    ma za malo liter. Przy wlasciwym kacie dolne krawedzie liter ukladaja sie w kilkadziesiat ostrych linii.
    """
    import cv2
    import numpy as np

    height, width = gray.shape
    _, _, stats, _ = cv2.connectedComponentsWithStats((gray < 160).astype(np.uint8), connectivity=8)
    x, y, w, h = stats[1:, 0], stats[1:, 1], stats[1:, 2], stats[1:, 3]
    letters = (h > .004 * height) & (h < .03 * height) & (w > .002 * width) & (w < .1 * width)
    if letters.sum() < 150:
        return None
    centers, bottoms = (x + w / 2)[letters], (y + h)[letters]

    def score(angle):
        level = np.round((bottoms - math.tan(math.radians(angle)) * centers) / 2).astype(int)
        return float((np.bincount(level - level.min()) ** 2.).sum())

    coarse = {angle: score(angle) for angle in np.arange(-6, 6.1, .2)}
    best = max(coarse, key=coarse.get)
    if coarse[best] < 1.5 * float(np.median(list(coarse.values()))):
        return None
    return float(max(np.arange(best - .2, best + .21, .05), key=score))


def page_angle(img):
    """Kat, o ktory trzeba obrocic strone. Obrot rozmywa obraz, wiec prosta strona pozostaje bez zmian."""
    import cv2
    angle = text_angle(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    if angle is None:
        return grid_angle(img)
    return angle if abs(angle) >= 0.3 else 0.0


def deskew_page(img, angle=None):
    import cv2
    if angle is None:
        angle = grid_angle(img)
    if not angle:
        return img
    h, w = img.shape[:2]
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
    co, si = abs(matrix[0, 0]), abs(matrix[0, 1])
    width, height = math.ceil(w * co + h * si), math.ceil(w * si + h * co)
    matrix[:, 2] += ((width-w)/2, (height-h)/2)
    return cv2.warpAffine(img, matrix, (width, height), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


def detect_tables_with_cells(img_bgr, *, aligned=False) -> list[dict]:
    """Jeśli potrzeba obrotu, zwróć też obraz odniesienia dla współrzędnych."""
    image = img_bgr if aligned else deskew_page(img_bgr)
    tables = _tables(image)
    if image is not img_bgr:
        for table in tables:
            table["aligned_image"] = image
    return tables


def _tables(img_bgr):
    """
    Wykrywa tabele z liniami siatki na zeskanowanej stronie ksiazki
    oraz wyznacza dokladne wspolrzedne komorek (z obsluga rowspan/colspan).
    Odfiltrowuje diagramy/schematy blokowe (wymaga min. 2 szerokich linii poziomych i pionow).
    """
    import cv2
    import numpy as np

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape
    bw = (gray < 195).astype(np.uint8)

    bw_h = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((1, 5), np.uint8))
    bw_v = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((5, 1), np.uint8))

    h_len = max(40, int(W * 0.12))
    v_len = max(25, int(H * 0.032))

    h_mask = cv2.morphologyEx(bw_h, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (h_len, 1)))
    h_mask = cv2.dilate(h_mask, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3)))

    v_mask = cv2.morphologyEx(bw_v, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, v_len)))
    v_mask = cv2.dilate(v_mask, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 9)))

    inter = (h_mask > 0) & (v_mask > 0)
    grid = ((h_mask > 0) | (v_mask > 0)).astype(np.uint8)
    grid_conn = cv2.dilate(grid, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7)))

    n, labels, stats, _ = cv2.connectedComponentsWithStats(grid_conn, connectivity=8)

    def cluster_positions(proj_bool, min_gap: int = 10) -> list[int]:
        idx = np.where(proj_bool)[0]
        if len(idx) == 0:
            return []
        clusters = []
        cur = [int(idx[0])]
        for v in idx[1:]:
            if int(v) - cur[-1] <= min_gap:
                cur.append(int(v))
            else:
                clusters.append(int(round(sum(cur) / len(cur))))
                cur = [int(v)]
        clusters.append(int(round(sum(cur) / len(cur))))
        return clusters

    tables = []
    for i in range(1, n):
        x, y, w, h, _area = stats[i]
        if w < W * 0.35 or h < H * 0.05:
            continue
        comp_mask = (labels == i)
        if int((inter & comp_mask).sum()) < 10:
            continue

        sub_h = (h_mask[y:y + h, x:x + w] > 0)
        sub_v = (v_mask[y:y + h, x:x + w] > 0)

        full_h = cluster_positions(sub_h.mean(axis=1) >= 0.60, min_gap=10)
        if len(full_h) < 2:
            continue
        tall_v = cluster_positions(sub_v.mean(axis=0) >= 0.50, min_gap=10)
        if len(tall_v) < 1:
            continue

        rel_ys = cluster_positions(sub_h.mean(axis=1) >= 0.22, min_gap=10)
        rel_xs = cluster_positions(sub_v.mean(axis=0) >= 0.18, min_gap=10)

        if rel_ys and rel_ys[0] > 14:
            rel_ys = [0] + rel_ys
        if rel_ys and (h - 1 - rel_ys[-1] > 14):
            rel_ys = rel_ys + [h - 1]
        if rel_xs and rel_xs[0] > 20:
            rel_xs = [0] + rel_xs
        if rel_xs and (w - 1 - rel_xs[-1] > 20):
            rel_xs = rel_xs + [w - 1]

        if len(rel_ys) < 3 or len(rel_xs) < 3:
            continue

        row_ys = [y + ry for ry in rel_ys]
        col_xs = [x + cx for cx in rel_xs]
        n_rows = len(row_ys) - 1
        n_cols = len(col_xs) - 1

        def has_v_wall(r: int, c_edge: int) -> bool:
            y0, y1 = row_ys[r] + 3, row_ys[r + 1] - 3
            if y1 <= y0:
                return True
            xc = col_xs[c_edge]
            band = v_mask[y0:y1, max(0, xc - 4):min(W, xc + 5)] > 0
            return bool(band.any(axis=1).mean() >= 0.45)

        def has_h_wall(r_edge: int, c: int) -> bool:
            x0, x1 = col_xs[c] + 3, col_xs[c + 1] - 3
            if x1 <= x0:
                return True
            yc = row_ys[r_edge]
            band = h_mask[max(0, yc - 4):min(H, yc + 5), x0:x1] > 0
            return bool(band.any(axis=0).mean() >= 0.45)

        visited = [[False] * n_cols for _ in range(n_rows)]
        cells = []
        has_merges = False

        for r in range(n_rows):
            for c in range(n_cols):
                if visited[r][c]:
                    continue
                cs = 1
                while c + cs < n_cols and not visited[r][c + cs] and not has_v_wall(r, c + cs):
                    cs += 1
                rs = 1
                while r + rs < n_rows:
                    can_down = True
                    for cc in range(c, c + cs):
                        if visited[r + rs][cc] or has_h_wall(r + rs, cc):
                            can_down = False
                            break
                    if not can_down:
                        break
                    rs += 1
                for rr in range(r, r + rs):
                    for cc in range(c, c + cs):
                        visited[rr][cc] = True
                if rs > 1 or cs > 1:
                    has_merges = True
                cells.append({
                    "r": r,
                    "c": c,
                    "rowspan": rs,
                    "colspan": cs,
                    "bbox": (col_xs[c], row_ys[r], col_xs[c + cs], row_ys[r + rs]),
                })

        tables.append({
            "bbox": (int(x), int(y), int(x + w), int(y + h)),
            "n_rows": n_rows,
            "n_cols": n_cols,
            "cells": cells,
            "has_merges": has_merges,
        })

    tables.sort(key=lambda t: t["bbox"][1])
    return tables


def detect_diagonal_split(crop_bgr) -> tuple[str, tuple[int, int, int, int]] | None:
    """
    Wykrywa skosna linie dzielaca komorke naglowka tabeli ('tl_br' lub 'bl_tr'),
    np. 'Styl / Charakterystyka' w Tabeli 16, 'Podejście / Kryterium' w Tabeli 9.
    Wymaga wysokosci komorki >= 34 px oraz weryfikuje cienkosc linii wzdluż normalnej.
    Zwraca None albo (kind, (x1, y1, x2, y2)).
    """
    import cv2
    import numpy as np

    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    if w < 45 or h < 34:
        return None
    bw = (gray < 195).astype(np.uint8)

    n_pts = max(60, int(round(math.hypot(w, h) * 0.92)))
    t_vals = np.linspace(0.03, 0.97, n_pts)
    q1 = n_pts // 3
    q2 = (2 * n_pts) // 3
    max_dy = max(6, int(round(h * 0.15)))
    dy_step = 2 if max_dy > 10 else 1

    best_kind = None
    best_score = 0.0
    best_line = None

    for kind in ("tl_br", "bl_tr"):
        for dy1 in range(-max_dy, max_dy + 1, dy_step):
            for dy2 in range(-max_dy, max_dy + 1, dy_step):
                if kind == "tl_br":
                    y_start = float(dy1)
                    y_end = float((h - 1) + dy2)
                else:
                    y_start = float((h - 1) + dy1)
                    y_end = float(dy2)

                if abs(y_end - y_start) < h * 0.65:
                    continue

                dx = float(w - 1)
                dy = y_end - y_start
                ln = math.hypot(dx, dy)
                nx, ny = -dy / ln, dx / ln

                xs = t_vals * dx
                ys = y_start + t_vals * dy

                hit = np.zeros(n_pts, dtype=bool)
                for off in (-2.0, -1.0, 0.0, 1.0, 2.0):
                    xi = np.clip(np.round(xs + off * nx).astype(int), 0, w - 1)
                    yi = np.clip(np.round(ys + off * ny).astype(int), 0, h - 1)
                    hit |= (bw[yi, xi] > 0)

                cov = float(hit.mean())
                if cov < 0.50:
                    continue
                if float(hit[:q1].mean()) < 0.40 or float(hit[q2:].mean()) < 0.40:
                    continue

                max_run, cur_run = 0, 0
                for v in hit:
                    if v:
                        cur_run += 1
                        if cur_run > max_run:
                            max_run = cur_run
                    else:
                        cur_run = 0
                run_ratio = max_run / n_pts
                if run_ratio < 0.24:
                    continue

                x_p = np.clip(np.round(xs + 6.0 * nx).astype(int), 0, w - 1)
                y_p = np.clip(np.round(ys + 6.0 * ny).astype(int), 0, h - 1)
                x_m = np.clip(np.round(xs - 6.0 * nx).astype(int), 0, w - 1)
                y_m = np.clip(np.round(ys - 6.0 * ny).astype(int), 0, h - 1)
                side_p = bw[y_p, x_p] > 0
                side_m = bw[y_m, x_m] > 0
                n_hit = max(1, int(hit.sum()))
                both_thick = float((side_p & side_m & hit).sum()) / n_hit
                if both_thick > 0.25:
                    continue
                clean_line = float((~side_p & ~side_m & hit).sum()) / n_hit
                if clean_line < 0.40:
                    continue

                score = cov * 0.55 + run_ratio * 0.45
                if score > best_score:
                    best_score = score
                    best_kind = kind
                    best_line = (
                        0,
                        int(np.clip(round(y_start), 0, h - 1)),
                        w - 1,
                        int(np.clip(round(y_end), 0, h - 1)),
                    )

    if best_kind is not None and best_line is not None:
        return best_kind, best_line
    return None


def detect_footnote_rules(img_bgr, exclude_bboxes: list[tuple[int, int, int, int]] | None = None) -> list[tuple[float, tuple[int, int, int, int]]]:
    """
    Wykrywa krotka pozioma kreske oddzielajaca przypisy dolne.
    Wymaga pelnej izolacji kreski (czyste biale pasy nad i pod kreska oraz brak tekstu
    w tym samym wierszu po prawej i po lewej), bez szerokiego domykania morfologicznego,
    dzieki czemu gesty wiersz tekstu (np. 'skoncentrowane') nigdy nie zostaje pomylony z kreska.
    """
    import cv2
    import numpy as np

    exclude_bboxes = exclude_bboxes or []
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape
    bw = (gray < 195).astype(np.uint8)
    for (tx0, ty0, tx1, ty1) in exclude_bboxes:
        bw[max(0, ty0 - 4):min(H, ty1 + 4), max(0, tx0 - 4):min(W, tx1 + 4)] = 0

    # Domkniecie najwyzej 1x2 px (lata pojedyncza przerwe skanu, nie skleja odstepow miedzy literami!)
    bw_h = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((1, 2), np.uint8))
    min_w = max(45, int(W * 0.14))
    h_open = cv2.morphologyEx(bw_h, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (min_w, 1)))
    n, _lab, st, _ = cv2.connectedComponentsWithStats(h_open, connectivity=8)

    body_xs = np.where(bw[int(H * 0.15):int(H * 0.85), :] > 0)[1]
    left_margin = int(np.percentile(body_xs, 1)) if len(body_xs) > 100 else int(W * 0.08)

    gap_v = max(6, int(round(H * 0.008)))
    max_h = max(6, int(round(H * 0.006)))

    rules = []
    for i in range(1, n):
        x, y, w, h, _area = st[i]
        if not (int(H * 0.62) <= y <= int(H * 0.94)):
            continue
        if not (min_w <= w <= int(W * 0.48)):
            continue
        if h > max_h:
            continue
        if abs(x - left_margin) > int(W * 0.08) and x > int(W * 0.18):
            continue

        # 1) Izolacja pionowa: bialy odstep bezposrednio nad i pod kreska
        above_roi = bw[max(0, y - gap_v - 2):max(0, y - 2), x:x + w]
        below_gap = bw[min(H, y + h + 2):min(H, y + h + gap_v + 2), x:x + w]
        if above_roi.size > 0 and above_roi.mean() > 0.015:
            continue
        if below_gap.size > 0 and below_gap.mean() > 0.015:
            continue

        # 2) Izolacja pozioma: brak tekstu w tym samym wierszu po prawej i po lewej
        right_roi = bw[max(0, y - 4):min(H, y + h + 4), min(W, x + w + 8):min(W, int(W * 0.95))]
        if right_roi.size > 0 and right_roi.mean() > 0.012:
            continue
        left_roi = bw[max(0, y - 4):min(H, y + h + 4), max(0, left_margin - 4):max(0, x - 6)]
        if left_roi.size > 0 and left_roi.mean() > 0.02:
            continue

        # 3) Ponizej bialego odstepu musi istniec tekst przypisu
        below_text = bw[min(H, y + h + gap_v):min(H, y + h + int(H * 0.10)), max(0, x - 10):min(W, int(W * 0.92))]
        if int(below_text.sum()) < 40:
            continue

        rules.append((float(y), (int(x), int(y), int(w), int(h))))

    # Wybierz najnizszy poprawny separator przypisow
    rules.sort(key=lambda r: r[0], reverse=True)
    return rules[:1]


def arrow_head(comp, shaft, center) -> int:
    """
    Sprawdza, czy pierwsze wiersze maski sa grotem: waski czubek, ktory stopniowo rozszerza sie po obu
    stronach trzonu. Szeryf jest najszerszy na samym koncu, a choragiewka cyfry 1 jednostronna.
    Zwraca liczbe wierszy do najszerszego miejsca grotu albo 0.
    """
    import numpy as np

    rows = [np.where(row)[0] for row in comp[:max(5, len(comp) // 2)]]
    if not len(rows[0]):
        return 0
    widths = [int(xs[-1] - xs[0]) + 1 if len(xs) else 0 for xs in rows]
    widest = max(widths)
    depth = widths.index(widest)
    if widest < max(7, 2 * shaft, shaft + 4) or depth < max(3, 0.25 * widest):
        return 0
    if widths[0] > max(shaft + 2, 0.5 * widest) or not 0.25 * widest <= widths[depth // 2] <= 0.9 * widest:
        return 0
    # Poprzeczka litery t, f lub znaku † pojawia sie skokowo, ramiona grotu rosna wiersz po wierszu.
    if max(b - a for a, b in zip(widths, widths[1:depth + 1])) > max(3, 0.3 * widest):
        return 0
    # Czubek lezy w osi trzonu. W kursywnej cyfrze 1 jest przesuniety w bok.
    if abs((rows[0][0] + rows[0][-1]) / 2 - center) > max(1.0, 0.08 * widest):
        return 0
    # Ramiona rosna po obu stronach juz przed najszerszym miejscem. Gora litery t i flaga cyfry 1 tylko po jednej.
    xs = rows[round(0.65 * depth)]
    if min(center - xs[0], xs[-1] - center) < shaft / 2 + 0.08 * widest:
        return 0
    xs = rows[depth]
    return depth if min(center - xs[0], xs[-1] - center) >= 0.3 * widest else 0


def is_arrow_shaft(comp, shaft, top, bottom):
    """
    Miedzy grotami (top i bottom to ich dlugosci, 0 oznacza brak) trzon jest prosty i rowny, a koniec
    bez grotu tepy. Litery maja tam szeryf, zawiniecie albo kropke, a w kursywie pochyly trzon.
    """
    import numpy as np

    def past_head(side, depth):
        """Zadziory grotu siegaja za jego najszersze miejsce, ale niedaleko."""
        end = depth
        while depth and end < min(len(side), int(1.6 * depth) + 3) and np.ptp(np.where(side[end])[0]) + 1 > shaft + 2:
            end += 1
        return end

    h = len(comp)
    if not comp.any(axis=1).all():
        return False
    rows = [np.where(row)[0] for row in comp[past_head(comp, top):h - past_head(comp[::-1], bottom)]]
    if len(rows) < 4:
        return False
    centers = [(xs[0] + xs[-1]) / 2 for xs in rows]
    part = max(1, len(rows) // 4)
    if abs(np.mean(centers[:part]) - np.mean(centers[-part:])) > max(1.0, 0.04 * h):
        return False
    widths = [xs[-1] - xs[0] + 1 for xs in rows]
    inner = widths[2:-2] or widths  # Konce kresek bywaja zaokraglone.
    return max(widths) <= shaft + 2 and max(inner) - min(inner) <= 2


def in_text_line(box, stats):
    """Czy obok, na tej samej wysokosci i w odleglosci odstepu miedzy wyrazami, stoi inny znak."""
    x, y, w, h = box
    reach = max(24, min(45, 2.5 * h))
    for nx, ny, nw, nh, _area in stats[1:]:
        if nh < 0.4 * h or nh > 3 * h or (nx, ny, nw, nh) == box:
            continue
        overlap = min(y + h, ny + nh) - max(y, ny)
        gap = max(nx - x - w, x - nx - nw)
        if 0 <= gap <= reach and overlap >= 0.6 * min(h, nh):
            return True
    return False


def detect_standalone_arrows(img_bgr, exclude_bboxes: list[tuple[int, int, int, int]] | None = None) -> list[tuple[float, float, str, tuple[int, int, int, int]]]:
    """
    Wykrywa samodzielne strzalki poziome (———→, ←———, ←———→, →, ←, ↔) oraz pionowe (↓, ↑, ↕),
    ktore standardowe modele OCR pomijaja jako grafike.
    Ignoruje ramki tabel, poziome linie rozdzielajace, litery oraz wnetrza duzych schematow.
    Zwraca liste krotek: (y_top, x_left, symbol, (x, y, w, h)).
    """
    import cv2
    import numpy as np

    exclude_bboxes = exclude_bboxes or []
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape
    bw = (gray < 195).astype(np.uint8)

    for (tx0, ty0, tx1, ty1) in exclude_bboxes:
        bw[max(0, ty0 - 4):min(H, ty1 + 4), max(0, tx0 - 4):min(W, tx1 + 4)] = 0

    # Wykryj duze schematy/rysunki, zeby nie wyciagac pojedynczych strzalek ze srodka diagramow
    n0, _lab0, st0, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    diag_boxes = []
    for i in range(1, n0):
        x, y, w, h, _area = st0[i]
        if w > W * 0.15 and h > H * 0.08:
            diag_boxes.append((x - 10, y - 10, x + w + 10, y + h + 10))

    def inside_any(x: int, y: int, w: int, h: int, boxes) -> bool:
        cx, cy = x + w * 0.5, y + h * 0.5
        for bx0, by0, bx1, by1 in boxes:
            if bx0 <= cx <= bx1 and by0 <= cy <= by1:
                return True
        return False

    arrows: list[tuple[float, float, str, tuple[int, int, int, int]]] = []

    # 1) Strzalki poziome (np. "Niepewny marketing ———→ Pewny marketing")
    bw_h = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((1, 3), np.uint8))
    nh, labh, sth, _ = cv2.connectedComponentsWithStats(bw_h, connectivity=8)
    for i in range(1, nh):
        x, y, w, h, _area = sth[i]
        if not (24 <= w <= W * 0.78 and 7 <= h <= 28 and w >= 2.2 * h):
            continue
        if inside_any(x, y, w, h, diag_boxes):
            continue
        comp = (labh[y:y + h, x:x + w] == i)
        col_h = comp.sum(axis=0)
        tip_w = min(16, max(6, w // 4))
        mid_cols = col_h[tip_w:w - tip_w]
        if len(mid_cols) < 6:
            continue
        mid_med = float(np.median(mid_cols))
        mid_p90 = float(np.percentile(mid_cols, 90))
        if not (1.0 <= mid_med <= 5.5 and mid_p90 <= mid_med + 3.0):
            continue
        if (mid_cols > 0).mean() < 0.85:
            continue

        mid_ys = np.where(comp[:, tip_w:w - tip_w].any(axis=1))[0]
        if len(mid_ys) == 0:
            continue
        shaft_cy = float(mid_ys.mean())
        if not (0.20 * h <= shaft_cy <= 0.80 * h):
            continue
        has_left = arrow_head(comp.T, mid_med, shaft_cy)
        has_right = arrow_head(comp.T[::-1], mid_med, shaft_cy)
        if not (has_left or has_right) or not is_arrow_shaft(comp.T, mid_med, has_left, has_right):
            continue

        long_thr = max(95, int(W * 0.10))
        if has_left and has_right:
            sym = "←———→" if w >= long_thr else "↔"
        elif has_right:
            sym = "———→" if w >= long_thr else "→"
        else:
            sym = "←———" if w >= long_thr else "←"
        arrows.append((float(y), float(x), sym, (int(x), int(y), int(w), int(h))))

    # 2) Strzalki pionowe (np. miedzy elementami schematu listowego: ↓)
    bw_v = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((3, 1), np.uint8))
    nv, labv, stv, _ = cv2.connectedComponentsWithStats(bw_v, connectivity=8)
    for i in range(1, nv):
        x, y, w, h, _area = stv[i]
        if not (16 <= h <= 85 and 7 <= w <= 26 and h >= 1.6 * w):
            continue
        if inside_any(x, y, w, h, diag_boxes):
            continue
        comp = (labv[y:y + h, x:x + w] == i)
        # Domkniecie laczy przerwane kreski, ale tez wykrzyknik z jego kropka.
        if not (comp & (bw[y:y + h, x:x + w] > 0)).any(axis=1).all():
            continue
        row_w = comp.sum(axis=1)
        tip_h = min(12, max(5, h // 3))
        mid_rows = row_w[tip_h:h - tip_h]
        if len(mid_rows) < 4:
            continue
        mid_med = float(np.median(mid_rows))
        mid_p90 = float(np.percentile(mid_rows, 90))
        if not (1.0 <= mid_med <= 5.0 and mid_p90 <= mid_med + 2.5):
            continue
        if (mid_rows > 0).mean() < 0.85:
            continue

        # Os to srodek typowego wiersza. Haczyk litery J nie moze jej przesunac.
        shaft_cx = float(np.median([(xs[0] + xs[-1]) / 2 for xs in map(np.flatnonzero, comp[tip_h:h - tip_h]) if len(xs)]))
        if not (0.20 * w <= shaft_cx <= 0.80 * w):
            continue
        has_top = arrow_head(comp, mid_med, shaft_cx)
        has_bot = arrow_head(comp[::-1], mid_med, shaft_cx)
        if not (has_top or has_bot) or in_text_line((x, y, w, h), stv):
            continue
        if not is_arrow_shaft(comp, mid_med, has_top, has_bot):
            continue

        if has_top and has_bot:
            sym = "↕"
        elif has_bot:
            sym = "↓"
        else:
            sym = "↑"
        arrows.append((float(y), float(x), sym, (int(x), int(y), int(w), int(h))))

    return arrows
