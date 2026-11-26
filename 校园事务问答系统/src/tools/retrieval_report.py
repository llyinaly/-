"""检索抽样自检：对一批典型问法打印 Top-3 匹配与分数，用于人工核对召回质量。

用法：python tools/retrieval_report.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import matching          # noqa: E402
from db import get_conn  # noqa: E402

CASES = [
    ("转专业什么时候能申请", "转专业申请的流程与时间窗口"),
    ("怎么退课", "选课、退课与改选的时间安排"),
    ("成绩不对怎么复核", "成绩查询与成绩复核申请"),
    ("挂科了怎么办", "缓考、补考与重修的条件"),
    ("学籍信息身份证号写错了", "学籍信息更正（姓名、身份证号等）"),
    ("想休学一年", "休学、复学与退学的办理"),
    ("助学贷款怎么申请", "国家助学贷款申请与还款"),
    ("奖学金结果有意见", "奖学金评定、公示与异议处理"),
    ("换宿舍可以吗", "宿舍调换、入住与退宿"),
    ("寝室空调不制冷", "宿舍报修与水电问题"),
    ("书能借多久", "图书借阅期限、续借与超期处理"),
    ("图书馆没座位", "自习室与研讨间预约"),
    ("校园卡丢了", "校园卡挂失、补办与余额处理"),
    ("学费能缓交吗", "学费缴纳、缓缴与退费"),
    ("请假超过三天找谁批", "病假、事假与离校请假流程"),
    ("签了三方想违约", "三方协议签订、改派与违约"),
    ("怎么办在读证明", "在读证明、实习证明与成绩单开具"),
    ("毕业要修多少学分", "毕业学分审核与学位授予条件"),
    ("校园网连不上", "校园网认证、故障报修与网速问题"),
    ("最近压力很大睡不着", "校园心理支持与求助渠道"),
    ("宿舍进贼了", "校园安全事件与失窃处理"),
    ("食堂三楼几点关门", ""),          # 应未命中
    ("明天会下雨吗", ""),              # 应未命中
    ("怎么申请专利", ""),              # 应未命中
]


def main():
    conn = get_conn()
    ok = 0
    miss_ok = 0
    print(f"{'问题':<24}{'Top1 条目':<34}{'分数':<8}{'判定'}")
    print("-" * 84)
    for query, expect in CASES:
        ranked = matching.retrieve(conn, query, limit=3)
        top_score, top_item = (ranked[0] if ranked else (0, {"title": "无"}))
        hit = top_score >= 0.42
        if expect:
            passed = hit and top_item["title"] == expect
            ok += 1 if passed else 0
            verdict = "OK" if passed else "MISS"
        else:
            passed = not hit
            miss_ok += 1 if passed else 0
            verdict = "OK(未命中)" if passed else "FALSE-HIT"
        print(f"{query:<24}{top_item['title'][:17]:<34}{top_score:<8.3f}{verdict}")
        if not passed:
            for s, it in ranked[1:]:
                print(f"{'':24}  · {it['title'][:17]} {s:.3f}")
    total = len([c for c in CASES if c[1]]) + len([c for c in CASES if not c[1]])
    print("-" * 84)
    print(f"命中用例通过 {ok}/{len([c for c in CASES if c[1]])}；"
          f"未命中用例通过 {miss_ok}/{len([c for c in CASES if not c[1]])}")
    conn.close()
    return 0 if ok + miss_ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
