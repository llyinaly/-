"""初始化演示数据：账号、事务分类、知识条目与少量历史问答/工单。

用法：
    python seed.py --reset     # 重建数据库并写入演示数据
"""
import sys
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from db import get_conn, init_db, now

USERS = [
    # username, 姓名, 角色, 部门, 密码
    ("20230001", "张小满", "student", "计算机科学与技术 2023 级", "123456"),
    ("20230002", "林清和", "student", "软件工程 2023 级", "123456"),
    ("jwc01", "王老师", "staff", "教务处学籍科", "123456"),
    ("xsc01", "陈老师", "staff", "学生事务中心", "123456"),
    ("review01", "李老师", "expert", "教学质量管理办公室", "123456"),
    ("review02", "赵老师", "expert", "学生工作部", "123456"),
]

CATEGORIES = [
    ("XJ", "学籍与档案", 1),
    ("JW", "教务与选课", 2),
    ("KS", "考试与成绩", 3),
    ("ZZ", "奖助学金与资助", 4),
    ("SS", "宿舍与住宿", 5),
    ("TS", "图书馆与学习空间", 6),
    ("XY", "校园卡与缴费", 7),
    ("QJ", "请假与考勤", 8),
    ("SJ", "实习就业", 9),
    ("BY", "毕业与学位", 10),
    ("WL", "校园网络与信息服务", 11),
    ("AQ", "安全与心理支持", 12),
]

ITEMS = [
    dict(cat="JW", title="选课、退课与改选的时间安排", keywords="选课 退课 改选 抢课 补选 课程",
         patterns="什么时候可以选课\n选课系统什么时候开放\n怎么退课\n课选错了能改选吗\n选课时间",
         department="教务处教学运行科", contact="教务处在每学期开学前发布《选课通知》",
         answer="每学期选课分两轮：第一轮为预选（开学前 2 周开放），第二轮为补退选（开学第 1-2 周）。"
                "补退选结束后课程名单锁定，原则上不再受理个人改选；确因课程冲突或培养方案变动需要调整的，"
                "须在第 3 周内提交《课程调整申请表》，经学院教学副院长签字后交教务处。",
         steps="1. 登录教务系统，进入「选课」模块查看本人培养方案与已修课程；\n"
               "2. 在开放时段内选课或退课，系统实时校验学分上限与先修要求；\n"
               "3. 补退选结束后到「我的课表」核对，发现异常在 3 个工作日内联系学院教务员；\n"
               "4. 需人工调整的填写《课程调整申请表》，学院签字后送教务处教学运行科。",
         source="依据《本科教学管理规定》第三章及每学期选课通知（教学模拟整理）"),
    dict(cat="JW", title="学分不足或课程时间冲突的处理办法", keywords="学分 冲突 重修 超学分 课表冲突",
         patterns="学分不够怎么办\n两门课时间冲突\n想多选几门课可以吗\n超过学分上限",
         department="教务处教学运行科", contact="学院教务员先行审核",
         answer="正常学期选课学分上限按培养方案执行（一般为 25 学分上下，以当年通知为准）。"
                "毕业年级或修读辅修、双学位的学生可申请提高上限，需学院审核。"
                "课程时间冲突时，系统会拦截选课；确属必修课冲突的，由学院协调开课学期或安排替代课程，"
                "不得以「自行补听」方式替代课堂考核。",
         steps="1. 在教务系统导出个人学分统计，核对已修、在修与待修课程；\n"
               "2. 冲突课程先联系学院教务员，确认是否有平行班或下一学期开课；\n"
               "3. 需提高学分上限的，填写《超学分选课申请》，学院签署意见后提交教务处；\n"
               "4. 审批结果在 3 个工作日内于教务系统内反馈。",
         source="依据培养方案与选课通知（教学模拟整理）"),
    dict(cat="KS", title="成绩查询与成绩复核申请", keywords="成绩 查分 复核 分数 成绩单 GPA",
         patterns="成绩什么时候出\n怎么查成绩\n成绩不对怎么复核\n分数算错了\n打印成绩单",
         department="教务处考试中心", contact="成绩发布通知见教务系统首页",
         answer="课程成绩由任课教师在考核结束后两周内录入，学生可在教务系统「成绩查询」中查看。"
                "对成绩有异议的，应在成绩公布后 10 个工作日内提交《成绩复核申请表》，"
                "由开课学院组织复核；复核只核对登分、累分是否有误，不重新评阅试卷。"
                "成绩单打印可在自助打印机或教务处窗口办理。",
         steps="1. 登录教务系统核对课程名称、学分与成绩；\n"
               "2. 下载并填写《成绩复核申请表》，说明具体疑问（哪一项得分或合计）；\n"
               "3. 提交至开课学院教务员，学院在 5 个工作日内答复；\n"
               "4. 复核确有错误的，由学院报教务处更正并留档。",
         source="依据《课程考核与成绩管理办法》（教学模拟整理）"),
    dict(cat="KS", title="缓考、补考与重修的条件", keywords="缓考 补考 重修 挂科 不及格 缺考",
         patterns="考试没考能补考吗\n挂科了怎么办\n怎么申请缓考\n重修要交钱吗\n补考时间",
         department="教务处考试中心", contact="补考安排随学期初通知发布",
         answer="因病或其他不可抗力无法参加考试的，须在考前提交缓考申请并附证明材料（校医院证明等），"
                "经学院批准后参加下学期初的缓考。无故缺考者不能缓考。"
                "必修课不及格须重修或参加补考，补考仍不及格只能重修；重修按学分收取学费。"
                "缓考、补考成绩按实际得分记载，成绩单标注「缓考」「补考」。",
         steps="1. 考前填写《缓考申请表》，附校医院或相关单位证明，交学院教务员；\n"
               "2. 学院审核后报教务处备案，缓考名单在教务系统公布；\n"
               "3. 关注学期初补考（缓考）安排，按时参加；\n"
               "4. 需重修的在下学期选课期间自行选课。",
         source="依据《课程考核与成绩管理办法》（教学模拟整理）"),
    dict(cat="XJ", title="转专业申请的流程与时间窗口", keywords="转专业 换专业 跨学院 专业调整 面试",
         patterns="怎么转专业\n转专业什么时候申请\n转专业条件\n想换专业\n转专业面试",
         department="教务处学籍科", contact="每年 4 月发布转专业工作通知",
         answer="转专业一般在第一学年第二学期办理：4 月发布通知与计划，5 月学生报名并参加转入学院考核（笔试/面试），"
                "6 月公示名单，暑期完成学籍变更。基本条件为已修课程无不及格、无违纪处分，"
                "部分专业对成绩排名或基础课程有额外要求；艺术类、中外合作办学等特殊类型专业按招生政策执行，通常不得转入普通专业。",
         steps="1. 查看当年《转专业工作通知》，确认可转入专业、名额与考核方式；\n"
               "2. 在教务系统提交转专业申请，填写转专业理由与学业规划；\n"
               "3. 参加转入学院考核，等待公示；\n"
               "4. 公示无异议后由教务处办理学籍变更，需补修的课程按转入专业培养方案执行。",
         source="依据《普通本科生转专业管理办法》（教学模拟整理）"),
    dict(cat="XJ", title="学籍信息更正（姓名、身份证号等）", keywords="学籍 信息更正 姓名 身份证 信息错误 学信网",
         patterns="学籍信息错了\n身份证号不对\n改名字了学籍怎么办\n学信网信息不一致",
         department="教务处学籍科", contact="需本人携带证件到学籍科窗口办理",
         answer="学籍信息以招生录取数据为准，原则上在校期间不予变更。"
                "确因公安机关变更姓名、身份证号或录入错误的，须本人持身份证、户口簿（或公安机关出具的变更证明）"
                "到学籍科提交更正申请，经学校审核后报省级教育主管部门备案，学信网信息随之更新。"
                "切勿委托他人代办，也不要在非官方平台填写个人身份信息。",
         steps="1. 在学信网核对本人学籍状态，确认需更正的具体字段；\n"
               "2. 准备身份证原件、户口簿或公安变更证明；\n"
               "3. 到教务处学籍科窗口填写《学籍信息更正申请表》；\n"
               "4. 关注学信网更新结果，一般需 1-2 个月。",
         source="依据学籍管理规定（教学模拟整理）"),
    dict(cat="XJ", title="休学、复学与退学的办理", keywords="休学 复学 退学 病休 保留学籍",
         patterns="怎么办休学\n休学一年可以吗\n复学手续\n想退学\n因病休学",
         department="教务处学籍科", contact="需学院签署意见",
         answer="因病或其他特殊原因不能继续学习的，可申请休学，一般以一年为期，累计不超过两年。"
                "休学须提交申请及证明材料（因病需二级甲等以上医院诊断），经学院审核、教务处批准后办理，学籍保留。"
                "休学期满应在前一学期末提出复学申请，因病休学者需附康复证明。退学为终止学籍，需慎重，且按规定办理离校手续。",
         steps="1. 与辅导员、学院教务员沟通，说明休学原因与期限；\n"
               "2. 准备医院诊断证明等材料，填写《休学申请表》，学院签署意见；\n"
               "3. 教务处审批后办理离校手续、结清费用；\n"
               "4. 期满前提交《复学申请表》与康复证明，编入相应年级学习。",
         source="依据学籍管理规定（教学模拟整理）"),
    dict(cat="ZZ", title="国家助学贷款申请与还款", keywords="助学贷款 生源地 贷款 还款 利息 资助",
         patterns="怎么申请助学贷款\n生源地贷款怎么办\n贷款什么时候还\n助学贷款利息",
         department="学生资助管理中心", contact="每年 9 月集中办理",
         answer="家庭经济困难学生可申请生源地信用助学贷款（每年最高额度按国家当年政策执行），"
                "在户籍所在地县级学生资助管理中心办理，学校负责在校确认与回执录入。"
                "贷款在校期间利息由财政贴息，毕业后按合同约定还本付息，可申请还款宽限期。"
                "申请前须先完成家庭经济困难认定。",
         steps="1. 在「国家开发银行学生在线服务系统」注册并提交贷款申请；\n"
               "2. 与共同借款人到户籍地县级资助中心签订合同；\n"
               "3. 将回执交学校资助中心录入，学校确认后放款；\n"
               "4. 毕业前办理还款确认，关注还款计划与逾期记录。",
         source="依据国家助学贷款政策与学生资助管理办法（教学模拟整理）"),
    dict(cat="ZZ", title="奖学金评定、公示与异议处理", keywords="奖学金 评定 公示 综测 名额 异议",
         patterns="奖学金怎么评\n奖学金什么时候发\n对奖学金结果有意见\n综测怎么算",
         department="学生工作部学生资助中心", contact="评定细则见学院通知",
         answer="奖学金按学年评定，依据学业成绩、综合素质测评与日常表现，比例与金额按当年政策执行。"
                "流程为：学院组织初评 → 学院内公示不少于 5 个工作日 → 学校审核 → 发文表彰与发放。"
                "对公示结果有异议的，可在公示期内向学院学生工作办公室书面反映，学院应在 3 个工作日内答复；"
                "仍有异议可向学生资助中心申诉。",
         steps="1. 核对本人学业成绩与综测材料是否完整、按时提交；\n"
               "2. 关注学院公示名单与公示期限；\n"
               "3. 有异议的填写《奖学金评定异议申请表》，附具体事实与依据；\n"
               "4. 学院答复后仍有异议，向学生资助中心提交书面申诉。",
         source="依据奖学金评定办法（教学模拟整理）"),
    dict(cat="ZZ", title="家庭经济困难学生认定", keywords="困难认定 贫困生 建档立卡 低保 资助 绿色通道",
         patterns="困难生怎么认定\n家庭困难证明\n绿色通道是什么\n资助申请要什么材料",
         department="学生资助管理中心", contact="每年 9 月随新生入学办理",
         answer="家庭经济困难认定每学年一次，分为特别困难、困难、一般困难三档，作为助学贷款、助学金、勤工助学的依据。"
                "认定以学生申请、民主评议、学院审核、学校公示的程序开展，参考家庭收入、突发变故、残疾或低保等情况。"
                "建档立卡、低保、特困供养等对象可通过数据比对直接认定。新生可通过「绿色通道」先办理入学，后补办资助手续。",
         steps="1. 填写《家庭经济困难学生认定申请表》并作出诚信承诺；\n"
               "2. 提交相关佐证材料（低保证、残疾证、医疗支出凭证等）；\n"
               "3. 班级民主评议、学院审核；\n"
               "4. 学校公示无异议后确定档次，后续资助按档次申请。",
         source="依据家庭经济困难学生认定办法（教学模拟整理）"),
    dict(cat="SS", title="宿舍调换、入住与退宿", keywords="宿舍 调换 换宿舍 退宿 入住 床位 室友",
         patterns="想换宿舍怎么办\n宿舍怎么申请调换\n毕业退宿流程\n室友矛盾想换寝室",
         department="学生公寓管理服务中心", contact="各公寓楼管理员先登记",
         answer="宿舍调换须有正当理由（专业调整、身体原因、室友严重矛盾等），先向所在公寓楼管理员登记，"
                "由公寓管理中心统一协调空余床位，不得私下换锁、换床位。"
                "毕业退宿按学校统一安排办理，需清空个人物品、结清水电、交还钥匙与空调遥控器。",
         steps="1. 向本楼管理员说明情况并填写《宿舍调换申请表》；\n"
               "2. 学院辅导员签署意见（涉及矛盾需附说明）；\n"
               "3. 公寓管理中心协调床位并通知搬迁时间；\n"
               "4. 搬迁后到管理员处更新住宿登记。",
         source="依据学生公寓管理规定（教学模拟整理）"),
    dict(cat="SS", title="宿舍报修与水电问题", keywords="报修 宿舍维修 漏水 空调 热水 停电 水电费",
         patterns="宿舍坏了找谁修\n宿舍漏水\n空调不制冷\n寝室停电了\n热水没有了",
         department="学生公寓管理服务中心维修组", contact="各楼一层值班室登记报修",
         answer="宿舍设施故障通过楼内值班室或公寓服务小程序报修，写清房间号、故障现象与可上门时间。"
                "水电类紧急问题（跳闸、漏水）可先联系值班室，维修人员一般当日响应，"
                "涉及整栋停水停电由学校后勤统一公告。人为损坏按学校规定承担维修费用。",
         steps="1. 到一层值班室登记或在小程序提交报修单；\n"
               "2. 说明房间号、故障类型、是否影响安全；\n"
               "3. 保留报修编号，等待维修上门；\n"
               "4. 维修完成后确认并评价，未解决可再次催单。",
         source="依据公寓维修服务规范（教学模拟整理）"),
    dict(cat="TS", title="图书借阅期限、续借与超期处理", keywords="借书 还书 续借 超期 罚款 图书馆 借阅",
         patterns="书能借多久\n能借几天\n借书期限\n怎么续借\n书超期了怎么办\n最多能借几本\n图书馆开放时间",
         department="图书馆读者服务部", contact="借还书总台或图书馆公众号",
         answer="本科生一般可同时借阅 10 册，借期 30 天，可续借 2 次（每次 30 天），"
                "有他人预约或已超期的图书不能续借。超期按每册每天一定金额收取滞纳金（标准见馆内公告），"
                "超期未还将暂停借阅权限。寒暑假顺延，具体以图书馆通知为准。",
         steps="1. 在图书馆公众号或自助借还机查看在借清单与应还日期；\n"
               "2. 到期前在线续借，注意是否被预约；\n"
               "3. 已超期的先归还并结清滞纳金；\n"
               "4. 遗失图书按馆藏规定赔偿。",
         source="依据图书馆借阅规则（教学模拟整理）"),
    dict(cat="TS", title="自习室与研讨间预约", keywords="自习室 研讨间 座位 预约 占座 图书馆座位",
         patterns="自习室怎么预约\n图书馆没座位\n研讨间申请\n可以占座吗",
         department="图书馆学习支持中心", contact="图书馆座位预约系统",
         answer="图书馆自习座位与研讨间通过预约系统使用，需实名预约并按时签到；"
                "连续两次预约未签到将暂停预约权限。不得长期占座，管理人员有权清理超时未使用的物品。"
                "研讨间一般 3 人以上小组可预约，单次不超过 4 小时。",
         steps="1. 登录预约系统选择区域、时段；\n"
               "2. 到馆后在签到机或系统内签到；\n"
               "3. 离开超过 30 分钟请释放座位；\n"
               "4. 研讨间凭学生证在服务台领取钥匙。",
         source="依据学习空间管理办法（教学模拟整理）"),
    dict(cat="XY", title="校园卡挂失、补办与余额处理", keywords="校园卡 挂失 补卡 饭卡 余额 丢失 一卡通",
         patterns="校园卡丢了怎么办\n怎么补办校园卡\n卡里钱能退吗\n校园卡挂失电话",
         department="校园一卡通服务中心", contact="线上服务大厅或一卡通窗口",
         answer="校园卡遗失后应立即通过一卡通服务大厅、学校 App 或自助机挂失，冻结消费与门禁权限。"
                "补办需本人持身份证到一卡通服务中心办理，工本费按学校标准收取，原卡余额自动转入新卡。"
                "找到原卡且已挂失的，不能自行解挂，需到窗口办理。",
         steps="1. 立即线上挂失，确认消费记录是否有异常；\n"
               "2. 持身份证到一卡通服务中心填写补卡申请；\n"
               "3. 领取新卡后到自助机或窗口同步门禁权限；\n"
               "4. 原卡如被他人使用，向保卫处报告。",
         source="依据校园卡管理办法（教学模拟整理）"),
    dict(cat="XY", title="学费缴纳、缓缴与退费", keywords="学费 住宿费 缴费 缓缴 退费 欠费 缴费平台",
         patterns="学费怎么交\n学费能缓交吗\n退学费流程\n欠学费影响毕业吗",
         department="计划财务处收费管理科", contact="学校统一支付平台",
         answer="学费、住宿费按学年缴纳，通过学校统一支付平台在线支付，缴费后可在平台下载电子票据。"
                "家庭经济困难学生可申请缓缴，须在开学后两周内提交缓缴申请并经学院、资助中心审核，"
                "缓缴期限一般不超过当学年末。退费按实际在校时间与相关规定核算，需本人申请、学院确认。",
         steps="1. 登录统一支付平台核对缴费项目与金额；\n"
               "2. 在线支付并保存电子票据；\n"
               "3. 需缓缴的填写《学费缓缴申请表》，经学院与资助中心审核；\n"
               "4. 退费需提交申请与银行卡信息，财务处审核后原路退回。",
         source="依据收费管理办法（教学模拟整理）"),
    dict(cat="QJ", title="病假、事假与离校请假流程", keywords="请假 病假 事假 销假 离校 考勤 旷课",
         patterns="怎么请假\n请假超过三天\n病假要医院证明吗\n离校要办什么手续\n请假流程",
         department="学生工作部学生管理科", contact="学校请假系统（学工平台）",
         answer="请假通过学工平台在线申请：3 天以内由辅导员审批；3 天以上至 2 周由学院分管学生工作负责人审批；"
                "2 周以上报学生工作部审批。病假须附校医院或二级甲等以上医院证明。"
                "请假获批后应告知任课教师，返校后及时销假；未经批准缺课按旷课处理，累计旷课达到规定学时按学籍规定处理。",
         steps="1. 在学工平台提交请假申请，写明时间、事由、课程；\n"
               "2. 上传证明材料并选择审批人；\n"
               "3. 获批后告知任课教师与班委；\n"
               "4. 返校当天在平台销假，补交缺课作业。",
         source="依据学生考勤与请假管理规定（教学模拟整理）"),
    dict(cat="SJ", title="三方协议签订、改派与违约", keywords="三方协议 就业 违约 改派 报到证 签约",
         patterns="三方协议怎么签\n签了想毁约怎么办\n违约金多少\n改派手续\n就业协议盖章",
         department="就业指导中心", contact="就业指导中心窗口办理鉴证",
         answer="三方协议由学生、用人单位、学校三方签订，学校就业指导中心负责鉴证。"
                "签约前应确认岗位、薪酬、试用期与违约条款，避免空白协议。"
                "解约需原单位出具解约函，再办理改派或换发手续；多次解约可能影响后续推荐与诚信记录。"
                "违约金以协议约定为准，学校不代收。",
         steps="1. 与单位确认协议条款，特别是岗位、地点、违约金；\n"
               "2. 在就业系统填报签约信息；\n"
               "3. 携带协议书到就业指导中心鉴证盖章；\n"
               "4. 需解约的取得解约函后办理改派。",
         source="依据毕业生就业协议书管理办法（教学模拟整理）"),
    dict(cat="SJ", title="在读证明、实习证明与成绩单开具", keywords="在读证明 实习证明 成绩单 盖章 出国 材料",
         patterns="怎么开在读证明\n实习证明盖章\n英文成绩单\n出国材料盖章",
         department="教务处学籍科 / 学院办公室", contact="自助打印机与窗口",
         answer="在读证明可在教务系统自助打印机打印并加盖电子章，也可到学籍科窗口办理纸质盖章件。"
                "中英文成绩单由教务处出具，出国申请需提供课程说明的可向学院申请。"
                "实习证明由实习单位出具，学校只对校内实习或学院组织的实习出具证明，盖章须经学院审核。",
         steps="1. 明确用途（升学、签证、实习备案）与是否需要英文版；\n"
               "2. 自助打印机打印或在系统提交申请；\n"
               "3. 需学院盖章的携带材料到学院办公室；\n"
               "4. 核对姓名、专业、学号与印章是否完整。",
         source="依据证明出具规定（教学模拟整理）"),
    dict(cat="BY", title="毕业学分审核与学位授予条件", keywords="毕业 学位 学分审核 论文 答辩 学位证 清考",
         patterns="毕业要多少学分\n学位证条件\n毕业审核什么时候\n论文答辩没过怎么办\n清考还有吗",
         department="教务处学籍科 / 各学院学位评定分委员会", contact="毕业审核通知见教务系统",
         answer="毕业须修满培养方案规定学分、完成毕业设计（论文）并通过答辩，且无未解除的纪律处分。"
                "学位授予还要求平均绩点或核心课程成绩达到学校规定，具体要求以《学士学位授予实施细则》为准。"
                "毕业审核分预审（第 7 学期）与终审（第 8 学期），未达标的按结业处理，可在规定年限内补修后申请换发毕业证。",
         steps="1. 第 7 学期核对培养方案完成情况与缺口课程；\n"
               "2. 按学院安排完成毕业设计选题、中期检查与答辩；\n"
               "3. 提交毕业申请，学院初审、教务处终审；\n"
               "4. 有处分未解除的先按程序申请解除。",
         source="依据毕业与学位授予规定（教学模拟整理）"),
    dict(cat="WL", title="校园网认证、故障报修与网速问题", keywords="校园网 上网 认证 断网 网速 报修 VPN",
         patterns="校园网怎么连\n连不上网\n网速太慢\n校外怎么访问图书馆数据库\n校园网密码",
         department="信息化建设与管理中心", contact="网络服务大厅 / 服务热线",
         answer="校园网使用统一身份认证登录，宿舍区与教学区账号互通；首次使用需在自助服务页激活并设置密码。"
                "无法认证时先确认账号状态与欠费情况，再尝试更换终端或重启路由器；"
                "校外访问校内数据库需通过学校 VPN 或 CARSI 认证，不得使用第三方代理。",
         steps="1. 打开认证页面，确认账号未被锁定；\n"
               "2. 宿舍网络检查路由器与网线，重启设备；\n"
               "3. 通过服务大厅提交报修，注明楼栋、房间号与故障现象；\n"
               "4. 校外访问使用学校 VPN 客户端登录。",
         source="依据校园网络使用规范（教学模拟整理）"),
    dict(cat="AQ", title="校园心理支持与求助渠道", keywords="心理咨询 心理 压力 情绪 抑郁 求助 辅导员",
         patterns="心理压力大怎么办\n学校有心理咨询吗\n怎么预约心理咨询\n情绪低落\n睡不着焦虑",
         department="心理健康教育中心", contact="心理健康教育中心预约系统 / 辅导员",
         answer="学校心理健康教育中心提供免费个体咨询与团体辅导，可在线预约，咨询内容保密。"
                "出现持续两周以上的情绪低落、失眠、注意力下降，或明显影响学习生活时，建议尽快预约咨询；"
                "紧急情况可直接联系辅导员、宿舍管理员或校医院，也可拨打 24 小时心理援助热线。",
         steps="1. 在心理健康教育中心平台注册并预约（可选择咨询师与时段）；\n"
               "2. 按预约时间到中心面谈，如需改期提前 24 小时取消；\n"
               "3. 需要长期支持的可在首访后申请连续咨询；\n"
               "4. 危机情况立即联系辅导员或拨打急救/援助热线。",
         source="依据心理健康教育工作实施办法（教学模拟整理）"),
    dict(cat="AQ", title="校园安全事件与失窃处理", keywords="安全 失窃 丢东西 报警 保卫处 校园110 诈骗 进贼 被盗 偷东西",
         patterns="东西被偷了怎么办\n宿舍进贼了\n宿舍被盗\n校园里遇到危险\n怎么联系保卫处\n接到诈骗电话\n贵重物品丢了",
         department="保卫处", contact="校园 110 值班室（24 小时）",
         answer="发生失窃、纠纷或人身安全事件，应第一时间联系保卫处（校园 110），保留现场与证据，必要时报警 110。"
                "涉及电信诈骗不要转账、不要点击链接，立即挂断并联系辅导员与保卫处，可拨打 96110 咨询。"
                "监控调取须由保卫处按流程审批，个人不得私自查看他人影像。",
         steps="1. 确保人身安全，远离危险现场；\n"
               "2. 拨打校园 110 或到就近值班室报案，说明时间、地点、损失；\n"
               "3. 保留聊天记录、转账凭证等证据；\n"
               "4. 配合做笔录与后续调查，需要时向公安机关报案。",
         source="依据校园安全管理规定（教学模拟整理）"),
]

# 供审核流程演示：一条待审核、一条草稿、一条已下线
PENDING_ITEMS = [
    dict(cat="JW", title="课程免听、免修申请条件", keywords="免听 免修 自学 考试资格",
         patterns="可以申请免听吗\n免修要什么条件\n不去上课能考试吗",
         department="教务处教学运行科", contact="学院教务员审核",
         answer="学业成绩优秀且自学能力强的学生可申请免听，须在开课两周内提交申请、附自学计划，经任课教师与学院同意后备案，"
                "免听不免考，仍须完成作业与考核；免修仅适用于转专业后重复修读的相同课程，须提供原课程成绩单。",
         source="依据课程修读管理规定（教学模拟整理，待审核）"),
]
DRAFT_ITEMS = [
    dict(cat="XY", title="校园卡消费明细查询与异常申诉", keywords="消费明细 异常扣费 一卡通 查流水",
         patterns="校园卡被多扣钱\n怎么查消费记录\n刷卡扣错钱",
         department="校园一卡通服务中心", contact="一卡通窗口",
         answer="（草稿）消费明细可在服务大厅查询，异常扣费需在 7 天内提交申诉并附消费时间地点，由一卡通中心调取终端日志核实后退补。",
         source="教学模拟整理，尚待补充流程细节"),
]


def seed(reset=False):
    conn = get_conn()
    try:
        init_db()
        if reset:
            conn.executescript(
                "DROP TABLE IF EXISTS ticket_events; DROP TABLE IF EXISTS tickets;"
                "DROP TABLE IF EXISTS ask_logs; DROP TABLE IF EXISTS kb_events;"
                "DROP TABLE IF EXISTS kb_items; DROP TABLE IF EXISTS categories;"
                "DROP TABLE IF EXISTS users;")
            init_db()
        existing = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        if existing:
            print("数据库中已有数据，跳过写入（加 --reset 可重建）")
            return

        for username, name, role, dept, pwd in USERS:
            conn.execute(
                """INSERT INTO users (username, display_name, role, department, password_hash, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (username, name, role, dept, generate_password_hash(pwd, method="pbkdf2:sha256:200000"), now()),
            )
        for code, name, sort in CATEGORIES:
            conn.execute("INSERT INTO categories (code, name, sort) VALUES (?, ?, ?)", (code, name, sort))

        cat_id = {r["code"]: r["id"] for r in conn.execute("SELECT * FROM categories").fetchall()}
        user_id = {r["username"]: r["id"] for r in conn.execute("SELECT * FROM users").fetchall()}

        def insert_item(item, status, creator, reviewer=None, review_note=""):
            ts = now()
            published = status == "published"
            conn.execute(
                """INSERT INTO kb_items (title, category_id, question_patterns, keywords, answer, steps,
                                         department, contact, source_note, status, version,
                                         created_by, reviewed_by, review_note, published_at, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)""",
                (item["title"], cat_id[item["cat"]], item.get("patterns", ""), item.get("keywords", ""),
                 item["answer"], item.get("steps", ""), item.get("department", ""), item.get("contact", ""),
                 item.get("source", ""), status, creator, reviewer, review_note,
                 ts if published else None, ts, ts),
            )
            item_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
            action = {"published": ("approve", "pending_review", "published"),
                      "pending_review": ("submit", "draft", "pending_review"),
                      "draft": ("create", "", "draft"),
                      "archived": ("archive", "published", "archived")}[status]
            conn.execute(
                """INSERT INTO kb_events (kb_item_id, actor_id, action, from_status, to_status, note, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (item_id, reviewer or creator, action[0], action[1], action[2], "初始化演示数据", ts),
            )
            conn.execute("UPDATE kb_items SET view_count = ?, asked_count = ? WHERE id = ?",
                         (item_id * 3 % 40, item_id * 2 % 18, item_id))
            return item_id

        staff = user_id["jwc01"]
        expert = user_id["review01"]
        for item in ITEMS:
            insert_item(item, "published", staff, expert, "初始审核通过")
        pending_id = insert_item(PENDING_ITEMS[0], "pending_review", user_id["xsc01"])
        insert_item(DRAFT_ITEMS[0], "draft", staff)
        archived = dict(ITEMS[0], title="（旧版）选课补选说明")
        archived["answer"] = "本条为已下线的历史通知，内容已被新版选课说明替代。"
        insert_item(archived, "archived", staff, expert, "通知换版，旧条目下线")

        # 演示历史问答
        student = user_id["20230001"]
        student2 = user_id["20230002"]
        demo_asks = [
            (student, "转专业什么时候能申请", 5, 0.83, 1),
            (student, "成绩复核怎么弄", 3, 0.71, 1),
            (student, "校园卡丢了怎么办", 15, 0.79, 1),
            (student2, "宿舍想换一个", 11, 0.66, 1),
            (student2, "校园网连不上", 21, 0.62, 0),
            (student, "食堂三楼营业时间", None, 0.18, 0),
            (student, "校医院能洗牙吗", None, 0.12, 0),
        ]
        base = datetime.now() - timedelta(days=6)
        for i, (uid, q, item_id, score, hit) in enumerate(demo_asks):
            conn.execute(
                """INSERT INTO ask_logs (user_id, question, normalized, matched_item_id, score, hit,
                                         safety_label, feedback, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, '', ?, ?)""",
                (uid, q, q, item_id, score, hit, 1 if hit else None,
                 (base + timedelta(days=i)).strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )

        # 演示工单：待受理、已答复各一条
        def insert_ticket(student_id, question, status, priority="normal", answer=None,
                          staff_id=None, rating=None, cat=None, days=0):
            ts = (base + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
            ts_answered = (base + timedelta(days=days, hours=6)).strftime("%Y-%m-%d %H:%M:%S")
            no = "WX-" + (base + timedelta(days=days)).strftime("%Y%m%d") + f"-00{student_id}"
            conn.execute(
                """INSERT INTO tickets (ticket_no, student_id, question, category_id, priority, status,
                                        assigned_staff_id, answer, answered_at, closed_at, rating, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (no, student_id, question, cat_id.get(cat) if cat else None, priority, status,
                 staff_id, answer, ts_answered if answer else None,
                 ts_answered if status == "closed" else None, rating, ts, ts),
            )
            tid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
            conn.execute(
                """INSERT INTO ticket_events (ticket_id, actor_id, action, from_status, to_status, note, created_at)
                   VALUES (?, ?, 'create', '', 'pending', '学生提交工单', ?)""",
                (tid, student_id, ts))
            if answer:
                conn.execute(
                    """INSERT INTO ticket_events (ticket_id, actor_id, action, from_status, to_status, note, created_at)
                       VALUES (?, ?, 'answer', 'processing', 'answered', '管理员答复', ?)""",
                    (tid, staff_id, ts))
            return no

        insert_ticket(student, "校园卡补办后门禁还是刷不开，已经跑了两趟服务中心", "pending",
                      cat="XY", days=2)
        insert_ticket(student2, "上学期补考成绩到现在系统里还是空的，影响评奖学金", "answered",
                      staff_id=staff, cat="KS", days=4,
                      answer="已核实：补考成绩由开课学院在第 3 周统一录入，本学期补考数据于 9 月 28 日汇总，"
                              "你的《高等数学》补考成绩已录入，可在教务系统查看；如仍为空，请把课程代码发给学籍科，我们代为催办。")
        print("演示数据写入完成：%d 个用户，%d 条知识条目" %
              (len(USERS), len(ITEMS) + 3))
    finally:
        conn.close()


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
