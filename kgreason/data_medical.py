"""自建医疗小图谱的数据。

三元组来自本人课程报告3 的小组项目（整理成教学用的小图谱，原文件 kg.py 以 Python 字面量给出）。
这里只保留数据字面量，图谱的构建和索引在 graph.py / datasets.py 里重写。
数据不求医学上完备，但每条三元组尽量符合常识。保留了"乏力""咳嗽"这类枢纽实体，
用来观察盲目搜索在多跳下的爆炸。
"""

# 每种关系标注 (头实体类型, 尾实体类型)
RELATIONS = {
    "典型症状": ("疾病", "症状"),
    "病因": ("疾病", "病因"),
    "一线药物": ("疾病", "药物"),
    "典型检查": ("疾病", "检查"),
    "所属科室": ("疾病", "科室"),
    "并发": ("疾病", "疾病"),
    "副作用": ("药物", "症状"),
    "用药禁忌": ("药物", "疾病"),
    "可用于治疗": ("药物", "疾病"),
    "检查归属科室": ("检查", "科室"),
}

# 关系在问句里的常见说法，手工启发函数用它做词面匹配
REL_SYNONYMS = {
    "典型症状": ["典型症状", "表现", "有哪些症状"],
    "病因": ["病因", "由什么引起", "因为什么"],
    "一线药物": ["一线药物", "常用药物", "常用药", "首选药", "用什么药"],
    "典型检查": ["典型检查", "做什么检查", "确诊需要做"],
    "所属科室": ["所属科室", "挂哪个科", "挂号", "哪个科", "就诊", "负责诊治"],
    "并发": ["并发", "并发症", "继发"],
    "副作用": ["副作用", "不良反应", "引起什么不适"],
    "用药禁忌": ["禁忌", "禁用", "不能用"],
    "可用于治疗": ["可以用来治疗", "还能治疗哪些疾病", "用于治疗哪些疾病"],
    "检查归属科室": ["在哪个科室做", "在哪个科做", "哪个科室做"],
}

# 逆向遍历时给解释生成器用的说法
REL_REVERSE_TEXT = {
    "典型症状": "是…的典型症状",
    "病因": "由…引起",
    "一线药物": "作为…的一线药物",
    "典型检查": "作为…的典型检查",
    "所属科室": "负责诊治…",
    "并发": "被…并发",
    "副作用": "由…引起",
    "用药禁忌": "被禁用于…",
    "可用于治疗": "由…治疗",
    "检查归属科室": "由…科室开展",
}

# 疾病：症状 / 病因 / 一线药物 / 典型检查 / 科室 / 并发症
DISEASE_SPEC = {
    "糖尿病": {
        "symptoms": ["多饮多尿", "体重下降", "视物模糊", "乏力"],
        "causes": ["遗传因素", "肥胖", "高糖饮食", "缺乏运动"],
        "drugs": ["二甲双胍", "胰岛素"],
        "exams": ["空腹血糖", "糖化血红蛋白"],
        "depts": ["内分泌科"],
        "complications": ["冠心病", "糖尿病视网膜病变", "慢性肾炎"],
    },
    "糖尿病视网膜病变": {
        "symptoms": ["视物模糊", "视野缺损"],
        "causes": [],
        "drugs": [],
        "exams": ["眼底检查"],
        "depts": ["眼科"],
        "complications": [],
    },
    "高血压": {
        "symptoms": ["头痛", "头晕", "心悸"],
        "causes": ["高盐饮食", "肥胖", "遗传因素"],
        "drugs": ["硝苯地平", "卡托普利"],
        "exams": ["动态血压监测", "心电图"],
        "depts": ["心内科"],
        "complications": ["脑卒中", "冠心病", "心力衰竭"],
    },
    "冠心病": {
        "symptoms": ["胸痛", "胸闷", "心悸"],
        "causes": ["吸烟", "高盐饮食", "肥胖"],
        "drugs": ["阿司匹林", "硝酸甘油"],
        "exams": ["心电图", "冠脉造影"],
        "depts": ["心内科"],
        "complications": ["心力衰竭"],
    },
    "心力衰竭": {
        "symptoms": ["胸闷", "呼吸困难", "下肢水肿", "乏力"],
        "causes": ["长期饮酒"],
        "drugs": ["卡托普利"],
        "exams": ["心脏彩超", "心电图"],
        "depts": ["心内科"],
        "complications": [],
    },
    "心房颤动": {
        "symptoms": ["心悸", "胸闷", "头晕"],
        "causes": ["长期饮酒"],
        "drugs": ["华法林"],
        "exams": ["心电图", "心脏彩超"],
        "depts": ["心内科"],
        "complications": ["脑卒中"],
    },
    "脑卒中": {
        "symptoms": ["头痛", "头晕", "视野缺损"],
        "causes": ["吸烟", "高盐饮食"],
        "drugs": ["阿司匹林", "华法林"],
        "exams": ["头颅CT"],
        "depts": ["神经内科"],
        "complications": [],
    },
    "偏头痛": {
        "symptoms": ["头痛", "恶心呕吐"],
        "causes": ["遗传因素"],
        "drugs": ["阿司匹林"],
        "exams": ["头颅CT"],
        "depts": ["神经内科"],
        "complications": [],
    },
    "支气管哮喘": {
        "symptoms": ["呼吸困难", "咳嗽", "胸闷"],
        "causes": ["遗传因素", "吸烟"],
        "drugs": ["沙美特罗替卡松", "布地奈德"],
        "exams": ["肺功能检查"],
        "depts": ["呼吸内科"],
        "complications": ["慢性阻塞性肺疾病"],
    },
    "慢性阻塞性肺疾病": {
        "symptoms": ["咳嗽", "咳痰", "呼吸困难"],
        "causes": ["吸烟"],
        "drugs": ["沙美特罗替卡松"],
        "exams": ["肺功能检查", "胸部X线"],
        "depts": ["呼吸内科"],
        "complications": ["心力衰竭"],
    },
    "肺炎": {
        "symptoms": ["发热", "咳嗽", "咳痰", "胸痛"],
        "causes": ["病毒感染"],
        "drugs": ["阿莫西林"],
        "exams": ["胸部X线"],
        "depts": ["呼吸内科"],
        "complications": [],
    },
    "肺结核": {
        "symptoms": ["咳嗽", "咯血", "发热", "盗汗", "乏力"],
        "causes": [],
        "drugs": ["异烟肼", "利福平"],
        "exams": ["痰涂片抗酸染色", "胸部X线"],
        "depts": ["感染科"],
        "complications": [],
    },
    "胃炎": {
        "symptoms": ["上腹痛", "腹胀", "恶心呕吐"],
        "causes": ["幽门螺杆菌感染", "长期饮酒"],
        "drugs": ["奥美拉唑"],
        "exams": ["幽门螺杆菌呼气试验", "胃镜"],
        "depts": ["消化内科"],
        "complications": ["胃溃疡"],
    },
    "胃溃疡": {
        "symptoms": ["上腹痛", "反酸烧心", "恶心呕吐"],
        "causes": ["幽门螺杆菌感染", "长期饮酒"],
        "drugs": ["奥美拉唑", "枸橼酸铋钾"],
        "exams": ["胃镜"],
        "depts": ["消化内科"],
        "complications": [],
    },
    "胃食管反流病": {
        "symptoms": ["反酸烧心", "胸痛", "咳嗽"],
        "causes": ["肥胖", "长期饮酒"],
        "drugs": ["奥美拉唑"],
        "exams": ["胃镜"],
        "depts": ["消化内科"],
        "complications": [],
    },
    "慢性肾炎": {
        "symptoms": ["下肢水肿", "血尿", "乏力"],
        "causes": ["遗传因素"],
        "drugs": ["卡托普利"],
        "exams": ["尿常规", "肾功能检查", "24小时尿蛋白定量"],
        "depts": ["肾内科"],
        "complications": [],
    },
    "尿路感染": {
        "symptoms": ["尿频尿急", "血尿", "发热"],
        "causes": ["饮水过少"],
        "drugs": ["阿莫西林"],
        "exams": ["尿常规"],
        "depts": ["肾内科"],
        "complications": [],
    },
    "肾结石": {
        "symptoms": ["腰痛", "血尿", "恶心呕吐"],
        "causes": ["饮水过少", "嘌呤摄入过多"],
        "drugs": ["别嘌醇"],
        "exams": ["腹部B超", "尿常规"],
        "depts": ["泌尿外科"],
        "complications": ["尿路感染"],
    },
    "甲状腺功能亢进": {
        "symptoms": ["心悸", "手抖", "怕热多汗", "体重下降"],
        "causes": ["碘摄入异常", "遗传因素"],
        "drugs": ["甲巯咪唑"],
        "exams": ["甲状腺功能五项", "心电图"],
        "depts": ["内分泌科"],
        "complications": ["心房颤动"],
    },
    "甲状腺功能减退": {
        "symptoms": ["乏力", "怕冷", "便秘", "下肢水肿"],
        "causes": ["碘摄入异常"],
        "drugs": ["左甲状腺素"],
        "exams": ["甲状腺功能五项"],
        "depts": ["内分泌科"],
        "complications": [],
    },
    "类风湿关节炎": {
        "symptoms": ["关节肿痛", "晨僵", "乏力"],
        "causes": ["遗传因素", "吸烟"],
        "drugs": ["甲氨蝶呤"],
        "exams": ["类风湿因子检测"],
        "depts": ["风湿免疫科"],
        "complications": ["骨质疏松"],
    },
    "痛风": {
        "symptoms": ["关节肿痛"],
        "causes": ["嘌呤摄入过多", "长期饮酒", "肥胖"],
        "drugs": ["秋水仙碱", "别嘌醇"],
        "exams": ["血尿酸检测"],
        "depts": ["风湿免疫科"],
        "complications": ["慢性肾炎"],
    },
    "骨质疏松": {
        "symptoms": ["腰痛"],
        "causes": ["缺乏运动", "长期用糖皮质激素"],
        "drugs": [],
        "exams": ["骨密度检测"],
        "depts": ["内分泌科"],
        "complications": [],
    },
    "缺铁性贫血": {
        "symptoms": ["乏力", "头晕"],
        "causes": ["铁摄入不足"],
        "drugs": ["硫酸亚铁"],
        "exams": ["血常规"],
        "depts": ["血液科"],
        "complications": [],
    },
    "青光眼": {
        "symptoms": ["眼胀痛", "头痛", "视野缺损"],
        "causes": ["遗传因素"],
        "drugs": ["拉坦前列素"],
        "exams": ["眼压测量", "眼底检查"],
        "depts": ["眼科"],
        "complications": [],
    },
    "白内障": {
        "symptoms": ["视物模糊"],
        "causes": ["遗传因素"],
        "drugs": [],
        "exams": ["眼底检查"],
        "depts": ["眼科"],
        "complications": [],
    },
    "过敏性鼻炎": {
        "symptoms": ["鼻塞流涕", "打喷嚏"],
        "causes": ["遗传因素"],
        "drugs": ["氯雷他定"],
        "exams": ["过敏原检测"],
        "depts": ["耳鼻喉科"],
        "complications": [],
    },
    "带状疱疹": {
        "symptoms": ["皮疹", "神经痛"],
        "causes": ["病毒感染"],
        "drugs": ["阿昔洛韦"],
        "exams": [],
        "depts": ["皮肤科"],
        "complications": [],
    },
}

# 药物：副作用 / 用药禁忌 / 可用于治疗
DRUG_SPEC = {
    "二甲双胍": {"side_effects": ["恶心呕吐", "腹泻"], "contraindicated": ["心力衰竭"], "treats": ["糖尿病"]},
    "胰岛素": {"side_effects": [], "contraindicated": [], "treats": ["糖尿病"]},
    "硝苯地平": {"side_effects": ["头晕", "下肢水肿"], "contraindicated": [], "treats": ["高血压", "冠心病"]},
    "卡托普利": {"side_effects": ["咳嗽", "头晕"], "contraindicated": [], "treats": ["高血压", "心力衰竭"]},
    "阿司匹林": {"side_effects": ["恶心呕吐", "上腹痛"], "contraindicated": ["胃溃疡"], "treats": ["冠心病", "脑卒中"]},
    "硝酸甘油": {"side_effects": ["头痛", "头晕"], "contraindicated": ["青光眼"], "treats": ["冠心病"]},
    "华法林": {"side_effects": ["皮疹"], "contraindicated": ["胃溃疡"], "treats": ["心房颤动", "脑卒中"]},
    "沙美特罗替卡松": {"side_effects": ["手抖", "心悸"], "contraindicated": [], "treats": ["支气管哮喘", "慢性阻塞性肺疾病"]},
    "布地奈德": {"side_effects": ["咳嗽"], "contraindicated": ["肺结核"], "treats": ["支气管哮喘"]},
    "异烟肼": {"side_effects": ["恶心呕吐"], "contraindicated": [], "treats": ["肺结核"]},
    "利福平": {"side_effects": ["恶心呕吐", "皮疹"], "contraindicated": [], "treats": ["肺结核"]},
    "奥美拉唑": {"side_effects": ["腹泻", "头痛"], "contraindicated": [], "treats": ["胃炎", "胃溃疡", "胃食管反流病"]},
    "阿莫西林": {"side_effects": ["皮疹", "恶心呕吐"], "contraindicated": [], "treats": ["肺炎", "尿路感染"]},
    "枸橼酸铋钾": {"side_effects": ["便秘"], "contraindicated": [], "treats": ["胃溃疡", "胃炎"]},
    "秋水仙碱": {"side_effects": ["腹泻", "恶心呕吐"], "contraindicated": ["慢性肾炎"], "treats": ["痛风"]},
    "别嘌醇": {"side_effects": ["皮疹"], "contraindicated": [], "treats": ["痛风"]},
    "甲巯咪唑": {"side_effects": ["皮疹", "皮肤瘙痒"], "contraindicated": [], "treats": ["甲状腺功能亢进"]},
    "左甲状腺素": {"side_effects": ["心悸"], "contraindicated": [], "treats": ["甲状腺功能减退"]},
    "甲氨蝶呤": {"side_effects": ["恶心呕吐", "乏力"], "contraindicated": [], "treats": ["类风湿关节炎"]},
    "硫酸亚铁": {"side_effects": ["便秘", "恶心呕吐"], "contraindicated": [], "treats": ["缺铁性贫血"]},
    "拉坦前列素": {"side_effects": ["眼胀痛"], "contraindicated": [], "treats": ["青光眼"]},
    "氯雷他定": {"side_effects": ["乏力", "头痛"], "contraindicated": [], "treats": ["过敏性鼻炎"]},
    "阿昔洛韦": {"side_effects": ["恶心呕吐"], "contraindicated": [], "treats": ["带状疱疹"]},
}

# 检查项目归属的科室（在哪个科做）
EXAM_DEPT = {
    "空腹血糖": "内分泌科", "糖化血红蛋白": "内分泌科",
    "动态血压监测": "心内科", "心电图": "心内科", "冠脉造影": "心内科", "心脏彩超": "心内科",
    "头颅CT": "神经内科",
    "肺功能检查": "呼吸内科", "胸部X线": "呼吸内科",
    "痰涂片抗酸染色": "感染科",
    "胃镜": "消化内科", "幽门螺杆菌呼气试验": "消化内科", "肝功能检查": "消化内科",
    "尿常规": "肾内科", "肾功能检查": "肾内科", "24小时尿蛋白定量": "肾内科",
    "甲状腺功能五项": "内分泌科",
    "类风湿因子检测": "风湿免疫科", "血尿酸检测": "风湿免疫科",
    "骨密度检测": "内分泌科",
    "眼底检查": "眼科", "眼压测量": "眼科",
    "过敏原检测": "耳鼻喉科",
    "血常规": "血液科",
    "腹部B超": "泌尿外科",
}


def iter_triples():
    """把上面的配置展开成三元组 (头, 关系, 尾)。顺序固定，便于复现。"""
    for d, spec in DISEASE_SPEC.items():
        for s in spec["symptoms"]:
            yield (d, "典型症状", s)
        for c in spec["causes"]:
            yield (d, "病因", c)
        for g in spec["drugs"]:
            yield (d, "一线药物", g)
        for e in spec["exams"]:
            yield (d, "典型检查", e)
        for p in spec["depts"]:
            yield (d, "所属科室", p)
        for c2 in spec["complications"]:
            yield (d, "并发", c2)
    for g, spec in DRUG_SPEC.items():
        for s in spec["side_effects"]:
            yield (g, "副作用", s)
        for d in spec["contraindicated"]:
            yield (g, "用药禁忌", d)
        for d in spec["treats"]:
            yield (g, "可用于治疗", d)
    for e, p in EXAM_DEPT.items():
        yield (e, "检查归属科室", p)
