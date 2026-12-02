# 学生 AI 协作过程档案评估报告

- **学生 / 小组**：{{student_or_group}}
- **课程与作业任务**：{{course_and_assignment}}
- **任务评估模式**：`{{task_profile_label}}`
- **分析输入来源**：`{{file_name}}`（模式：`{{portfolio_mode}}`，识别工具：`{{schema_detected}}`）
- **评估日期**：{{evaluation_date}}
- **复核状态**：**{{review_status}}**（ICAP 置信度：`{{icap_confidence}}` | 总评置信度：`{{overall_confidence}}`）

---

## 第一部分：教师评估与复核参考

### 1. 核心评估结论

- **过程观测得分**：**{{observed_score}} / 100**（{{grade_display}}）
- **Thread 级 ICAP 认知诊断**：**{{icap_level}}**
- **人机协作模式**：**{{collaboration_mode}}**
- **一句话总评**：{{executive_summary}}

### 2. 客观行为指标（无 Token 脚本提取）

| 指标项 | 统计值 | 说明 |
| :--- | :--- | :--- |
| 实质去重用户轮次 | {{unique_substantive_user_turns}} 轮 | 原始 {{raw_user_turns}} 轮，剔除重复 {{duplicate_user_turns}} 轮、导出指令 {{export_meta_turns}} 轮 |
| 本课有效 / 离题轮次 | {{on_task_turns_count}} / {{off_topic_turns_count}} 轮 | 跨课或离题轮次已从认知评分中剔除 |
| 助手回复 / 工具调用 | {{assistant_messages}} 条 / {{total_tool_calls}} 次 | 平均每实质轮 {{tool_calls_per_substantive_turn}} 次（测试/检查 {{total_test_runs}} 次，工具报错 {{total_tool_errors}} 次） |
| 学生实质输入字数 / 占比 | {{user_chars_substantive}} 字（{{human_char_share_pct}}%） | 助手总输出 {{assistant_chars}} 字 |
| 提示词长度（最小 / 中位 / 最大） | {{len_min}} / {{len_median}} / {{len_max}} 字 | 反映单轮指令信息密度 |
| 时间跨度与活跃工作段 | {{pacing_summary}} | 超过 30 分钟间隔计为新工作段 |
| 成果物与对话外证据 | {{artifact_summary}} | 附交最终成果、离线修改记录或反思说明 |

{{off_topic_metrics_note}}

{{session_manifest_block}}

### 3. Turn 级对话意图分布（仅统计本课程有效轮次）

| 意图类别（改编自 StudyChat） | 轮次数 | 占比 | 代表轮次 |
| :--- | :--- | :--- | :--- |
| 任务界定与约束 (Task Framing) | {{cnt_framing}} | {{pct_framing}} | {{turns_framing}} |
| 概念与原理追问 (Conceptual Inquiry) | {{cnt_concept}} | {{pct_concept}} | {{turns_concept}} |
| 自带草稿与共建 (Drafting & Co-Creation) | {{cnt_draft}} | {{pct_draft}} | {{turns_draft}} |
| 核查与批判纠偏 (Verification & Critique) | {{cnt_verify}} | {{pct_verify}} | {{turns_verify}} |
| 直接委派生成 (Direct Delegation) | {{cnt_delegate}} | {{pct_delegate}} | {{turns_delegate}} |
| 机械继续 (Mechanical Continuation) | {{cnt_continue}} | {{pct_continue}} | {{turns_continue}} |
| **本课有效轮次合计** | **{{on_task_turns_count}}** | **100.0%** | - |

{{off_topic_note}}

### 4. 过程档案评分表（1.0 至 5.0 分，0.2 分步长）

{{d5_weight_note}}

| 评估维度 | 有效权重 | 得分 (1.0-5.0) | 加权分 | 关键日志 / 成果物证据 |
| :--- | :--- | :--- | :--- | :--- |
| 1. 任务界定与规范供给 | {{d1_weight_pct}} | {{d1_score}} | {{d1_weighted}} | {{d1_evidence}} |
| 2. 认知贡献与自主推理 | {{d2_weight_pct}} | {{d2_score}} | {{d2_weighted}} | {{d2_evidence}} |
| 3. 批判辨别与核验纠偏 | {{d3_weight_pct}} | {{d3_score}} | {{d3_weighted}} | {{d3_evidence}} |
| 4. 协作控制与迭代吸收 | {{d4_weight_pct}} | {{d4_score}} | {{d4_weighted}} | {{d4_evidence}} |
| 5. 人类归属与成果转化 | {{d5_weight_pct}} | {{d5_score}} | {{d5_weighted}} | {{d5_evidence}} |
| **合计** | **100.0%** | - | **{{observed_score}}** | **{{score_status_tag}}** |

#### 逐维质性评语与原文引证

- **任务界定与规范供给（{{d1_score}}/5.0）**：{{d1_commentary}}
- **认知贡献与自主推理（{{d2_score}}/5.0；ICAP：{{icap_level}}）**：{{d2_commentary}}
- **批判辨别与核验纠偏（{{d3_score}}/5.0）**：{{d3_commentary}}
- **协作控制与迭代吸收（{{d4_score}}/5.0）**：{{d4_commentary}}
- **人类归属与成果转化（{{d5_score_display}}）**：{{d5_commentary}}

### 5. 异常信号与教师复核建议（中立提示）

{{review_flags_block}}

#### 建议课堂口头验真问题（3 分钟抽问）

{{oral_check_block}}

---

## 第二部分：给学生的反馈与改进建议

*(本部分可直接反馈给学生或小组。)*

### 值得肯定的亮点

{{student_strengths_block}}

### 具体改进建议

{{coaching_tips_block}}
