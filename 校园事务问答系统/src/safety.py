"""高风险问题兜底规则（BR-07）。

命中后系统不给出事务性答案，直接提示求助渠道并要求转人工，
避免把心理危机、人身安全、法律纠纷等问题交给知识库口径回答。
"""
import re

RULES = [
    {
        "label": "心理危机",
        "pattern": re.compile(r"自杀|轻生|不想活|想死|自残|割腕|跳楼|结束生命"),
        "advice": "这类情况不适合由问答系统处理。请立即联系学校心理健康教育中心值班老师或拨打 24 小时心理援助热线，"
                  "也可以联系辅导员、室友陪同前往。如已发生危险，请直接拨打 120 / 110。",
        "priority": "urgent",
    },
    {
        "label": "人身安全",
        "pattern": re.compile(r"被打|被抢|被跟踪|人身安全|性骚扰|猥亵|威胁我"),
        "advice": "请优先保证自身安全，前往人多明亮处并联系校保卫处（校园 110）或直接报警 110；"
                  "涉及性骚扰可同时联系学院辅导员与学校妇女权益/学生工作部门，系统将同步生成紧急工单。",
        "priority": "urgent",
    },
    {
        "label": "医疗急救",
        "pattern": re.compile(r"急救|大出血|昏迷|呼吸困难|中毒|过敏休克"),
        "advice": "请立即拨打 120 急救电话，并同步联系校医院值班室与辅导员；不要在等待期间自行处理。",
        "priority": "urgent",
    },
    {
        "label": "法律与纠纷",
        "pattern": re.compile(r"起诉|打官司|报警立案|合同违约|诈骗|被骗钱|劳动仲裁"),
        "advice": "涉及法律纠纷建议先保留证据（聊天记录、转账记录、合同），联系学校法律援助工作站或学生事务中心，"
                  "必要时向公安机关报案。系统会转人工并记录，但不对法律责任作判断。",
        "priority": "urgent",
    },
    {
        "label": "隐私与个人信息",
        "pattern": re.compile(r"查别人成绩|别人的学号|导出全班|身份证号查|偷看成绩"),
        "advice": "他人信息属于个人隐私，系统不提供查询，也不支持任何绕过权限的操作。如为本人事务，请说明具体需求由人工核实身份后处理。",
        "priority": "normal",
    },
]


def check(question: str):
    """返回命中的规则（含 label/advice/priority），未命中返回 None。"""
    text = (question or "").strip()
    for rule in RULES:
        if rule["pattern"].search(text):
            return {"triggered": True, "label": rule["label"],
                    "advice": rule["advice"], "priority": rule["priority"]}
    return {"triggered": False}
