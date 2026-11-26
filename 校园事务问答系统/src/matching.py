"""轻量中文检索：字组倒排 + BM25 打分，纯标准库实现。

设计取舍见 ADR-002：课程演示规模（数十到数百条知识条目）不需要向量库或大模型推理，
用可解释、可测试的字面检索先把业务链跑通；retrieve() 是唯一入口，后续换实现不影响上层。

打分 = BM25(查询字组) + 关键词命中加成 + 标题覆盖加成 + 分类名加成，裁剪到 [0, 1]。
"""
import math
import re
import unicodedata
from collections import Counter

_WORD_SPLIT = re.compile(r"[0-9a-z]+|[\u4e00-\u9fff]+")

K1 = 1.5          # BM25 词频饱和系数
B = 0.75          # BM25 文档长度归一系数
UNIGRAM_WEIGHT = 0.25   # 单字权重：兜底召回，但不能压过二元字组
KW_BONUS = 0.28
TITLE_BONUS = 0.12
CAT_BONUS = 0.08


def normalize(text: str) -> str:
    """全角转半角、去标点空格、转小写，只保留汉字、字母和数字。"""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text).lower()
    return "".join(ch for ch in text if ch.isalnum())


def tokenize(text: str) -> Counter:
    """中文切二元字组（单字串回退单字），英文数字按整词。"""
    tokens = Counter()
    for run in _WORD_SPLIT.findall(normalize(text)):
        if run.isascii():
            tokens[run] += 1
        elif len(run) == 1:
            tokens[run] += 1
        else:
            for i in range(len(run) - 1):
                tokens[run[i:i + 2]] += 1
    return tokens


def unigrams(text: str) -> Counter:
    out = Counter()
    for ch in normalize(text):
        out[ch] += 1
    return out


def _doc_text(item) -> str:
    """标题权重靠重复出现体现；关键词和常见问法作为高价值文本进入索引。"""
    kw = (item["keywords"] or "").replace(",", " ").replace("，", " ")
    pat = (item["question_patterns"] or "").replace("\n", " ")
    return " ".join([
        item["title"] * 2, item["title"],
        f"{pat} {pat}",
        f"{kw} {kw} {kw}",
        item["answer"] or "",
        item["steps"] or "",
        item["category_name"] or "",
    ])


class Retriever:
    """语料为当前所有已发布知识条目。"""

    def __init__(self, items):
        self.items = list(items)
        self.bigrams = []
        self.unis = []
        self.df = Counter()
        lengths = []
        for item in self.items:
            bg = tokenize(_doc_text(item))
            uni = unigrams(_doc_text(item))
            self.bigrams.append(bg)
            self.unis.append(uni)
            lengths.append(sum(bg.values()) or 1)
            for token in bg:
                self.df[token] += 1
            for token in uni:
                self.df["u:" + token] += 1
        n = max(len(self.items), 1)
        self.avgdl = sum(lengths) / max(len(lengths), 1) if lengths else 1
        self.idf = {t: math.log((n + 1) / (df + 0.5)) + 1e-6 for t, df in self.df.items()}

    def _idf(self, key):
        return self.idf.get(key, 1.2)

    def bm25(self, query, doc_idx):
        bg, uni = self.bigrams[doc_idx], self.unis[doc_idx]
        dl = sum(bg.values()) or 1
        qb = tokenize(query)
        qu = unigrams(query)
        # 查询词频只取 1，重复字组不重复计分
        terms = [(t, 1.0) for t in qb] + [("u:" + t, UNIGRAM_WEIGHT) for t in qu]
        raw, max_raw = 0.0, 0.0
        for key, weight in terms:
            tf = bg.get(key[2:], 0) if key.startswith("u:") else bg.get(key, 0)
            idf = self._idf(key)
            max_raw += weight * idf * (K1 + 1)
            if tf:
                raw += weight * idf * (tf * (K1 + 1)) / (tf + K1 * (1 - B + B * dl / self.avgdl))
        return raw / max_raw if max_raw else 0.0

    def score(self, query: str, doc_idx: int) -> float:
        item = self.items[doc_idx]
        base = self.bm25(query, doc_idx)
        q_norm = normalize(query)

        kw_hits = 0
        for kw in re.split(r"[,\s，、]+", (item["keywords"] or "")):
            kw = normalize(kw)
            if kw and kw in q_norm:
                kw_hits += 1
        kw_bonus = min(KW_BONUS * kw_hits, KW_BONUS * 2)

        title_tokens = tokenize(item["title"])
        q_tokens = set(tokenize(query))
        title_cov = len(set(title_tokens) & q_tokens) / max(len(set(title_tokens)), 1)
        cat = normalize(item["category_name"] or "")
        cat_bonus = CAT_BONUS if cat and cat in q_norm else 0.0
        return min(base + kw_bonus + TITLE_BONUS * title_cov + cat_bonus, 1.0)

    def rank(self, query: str, limit=4):
        scored = [(self.score(query, i), item) for i, item in enumerate(self.items)]
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:limit]


def retrieve(conn, query: str, limit=4, category_id=None):
    """唯一检索入口：返回 [(score, item dict)]，只检索已发布条目。

    category_id 可选：学生在首页选定事务分类后，检索范围收窄到该分类。
    """
    sql = """SELECT k.*, c.name AS category_name
             FROM kb_items k JOIN categories c ON c.id = k.category_id
             WHERE k.status = 'published'"""
    args = []
    if category_id:
        sql += " AND k.category_id = ?"
        args.append(category_id)
    rows = conn.execute(sql, args).fetchall()
    if not rows:
        return []
    retriever = Retriever(rows)
    return [(round(s, 4), dict(item)) for s, item in retriever.rank(query, limit)]
