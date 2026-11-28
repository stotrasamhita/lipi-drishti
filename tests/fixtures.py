"""Build Vision-shaped responses from a simple description, for tests.

page = [paragraph, ...]; paragraph = [line, ...]; line = [word, ...];
word = "text" or ("text", confidence) or ("text", confidence, {char_index: confidence}).
The last word of a line gets EOL_SURE_SPACE (or HYPHEN if its text ends with "-",
which is then removed, as Vision does); the last word of a paragraph LINE_BREAK.
"""

def _nv(x0, y0, x1, y1):
    return {"normalizedVertices": [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]}


def page_response(n, paras, page_conf=0.95):
    text = []
    blocks = []
    y = 0.05
    for para in paras:
        pwords = []
        p_y0 = y
        for li, line in enumerate(para):
            x = 0.1
            for wi, word in enumerate(line):
                if isinstance(word, str):
                    word = (word, 0.98)
                t, c = word[0], word[1]
                weak = word[2] if len(word) > 2 else {}
                last_in_line = wi == len(line) - 1
                last_in_para = last_in_line and li == len(para) - 1
                hyphen = last_in_line and t.endswith("-") and not last_in_para
                if hyphen:
                    t = t[:-1]
                brk = "LINE_BREAK" if last_in_para else ("HYPHEN" if hyphen else ("EOL_SURE_SPACE" if last_in_line else "SPACE"))
                w = 0.02 * max(1, len(t))
                syms = []
                for k, ch in enumerate(t):
                    s = {"text": ch, "confidence": weak.get(k, c),
                         "boundingBox": _nv(x + k * 0.02, y, x + (k + 1) * 0.02, y + 0.03)}
                    if k == len(t) - 1:
                        s["property"] = {"detectedBreak": {"type": brk}}
                    syms.append(s)
                pwords.append({"boundingBox": _nv(x, y, x + w, y + 0.03), "symbols": syms, "confidence": c,
                               "property": {"detectedLanguages": [{"languageCode": "sa"}]}})
                text.append(t + {"SPACE": " ", "EOL_SURE_SPACE": "\n", "LINE_BREAK": "\n", "HYPHEN": "-\n"}[brk])
                x += w + 0.015
            y += 0.04
        blocks.append({
            "boundingBox": _nv(0.1, p_y0, 0.9, y),
            "paragraphs": [{"boundingBox": _nv(0.1, p_y0, 0.9, y), "words": pwords, "confidence": page_conf}],
            "blockType": "TEXT",
            "confidence": page_conf,
        })
        y += 0.02
    return {
        "fullTextAnnotation": {
            "pages": [{"property": {"detectedLanguages": [{"languageCode": "sa", "confidence": 0.9}]},
                       "width": 612, "height": 792, "blocks": blocks, "confidence": page_conf}],
            "text": "".join(text)[:-1],  # real Vision text has no final line break
        },
        "context": {"uri": "", "pageNumber": n},
    }


SAMPLE = {
    1: [[["श्रीगणेशाय", "नमः", "।"]],
        [["अथ", "सानं", "कृत्वा", ("विधि-", 0.95)], ["वत्", "पूजयेत्", "||", "१", "॥"]]],
    2: [[["॥", "स्मृतिकौस्तुभः", "॥"]],
        [["ततो", ("ब्राझे", 0.55), "मुहूर्ते", "तु"], [("गृहामि", 0.9, {2: 0.3}), "काeर्य", "च"]]],
    3: [[["॥", "स्मृतिकौस्तुभः", "॥"]],
        [["एवं", "विनायकत्रतं", "तत्रतत्र", "कुर्यात्", "।"]]],
    4: [[["॥", "स्मृतिकौस्तुभः", "॥"]], [["इति", "।"]], [["१२"]]],
}


def sample_book_responses():
    return {n: page_response(n, paras) for n, paras in SAMPLE.items()}

