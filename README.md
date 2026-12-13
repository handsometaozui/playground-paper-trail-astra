# Paper Trail · 可复查的科研阅读笔记

版本 1.0.0 ｜ Python 3.10+ ｜ 本地处理 ｜ [维护与问题反馈](https://github.com/handsometaozui/playground-paper-trail-astra/issues)

**从一条结论找回它成立的条件。** 读者可以先在卡片里比较不同研究，再按原章节追踪论证，最后查某个数究竟出现在摘要、正文还是表格。一个笔记 ID 连接方法、结果、局限和多个证据位置。Agent 写语义内容，脚本不调用模型或网络。

## 试读一次

下载本目录，保留四个入口和配套文件的相对位置。`SKILL.md` 是 Agent 使用说明，`notes.py` 负责索引调用、校验和导出，`source.py` 负责材料读取，`example.py` 是可选的本地示例。普通文本只需 Python 标准库。以下命令在本目录执行，Windows 可将 python3 换成 python 并启用 UTF-8 模式。

```bash
python3 example.py trial
python3 notes.py --base trial find 'noon' --around 1
python3 notes.py --base trial find '热通量' --notes
python3 notes.py --base trial check
```

trial 必须是新目录。示例程序写入虚构论文及合同，调用 scan、find、build 和 check，先注入错误再更正，临时修改来源检验指纹后还原。可打开 `trial/output/notes.md` 看完整示例，`trial/work/revision-001.json` 与 `revision-002.json` 可对照修订。普通任务不运行示例。

**输入摘录（虚构示例）**

> At noon pale roofs averaged 6 W/m² less heat flux than dark roofs.
>
> Table A. Paired difference at noon: 5 W/m².

**输出节选（示例，省略其余字段）**

```json
{"id":"F","role":"finding","state":"conflict",
 "claim":"浅色比深色低 6 W/m²，表 A 却列 5 W/m²。",
 "condition":"正午配对比较","links":["M","L"],
 "src":["D1.7","D1.8"],"tags":["heat flux","热通量"]}
```

查看 F 的 evidence 会看到 paper.md 的 L7 与 L8。顺着 M 可核查配对时间，L 提醒没有夜间测量。因此即使数字得到澄清，也不能直接主张全年节能。读者可把自己的论文放到新目录 `study/input/`，添加 `case.json`，示例内容为 `{"case_id":"study-1","output_contract":["case_id","answer","evidence","status","uncertainty"]}`，另放 task.md 描述具体需求。随后执行以下步骤。

```bash
python3 notes.py --base study scan
python3 notes.py --base study show
python3 notes.py --base study find --limit 25
python3 notes.py --base study find --cues
python3 notes.py --base study build study/work/patch.json
python3 notes.py --base study check
```

在 build 前按 SKILL.md 的 JSON 示例填好 patch.json，使用本次实际块号和原文。可重复提交不同批次，按需 `find --notes` 搜索。PDF 另可运行 `python3 notes.py --base study page D1 2 --layout`，去掉 --layout 则渲染到 work 目录。平台无需 --base，使用 /input、/app/work、/app/output。工具从不写入输入目录，示例只操作自建目录。

## 环境与输入

| 材料 | 读取方式与安装 | 定位边界 |
|---|---|---|
| UTF-8 文本、Markdown、JSON、JSONL、CSV、TSV、TeX、XML | 标准库，JSON 展开字段，其他主要按行 | 原文行或 JSON 路径。长行拆块，part 从 1 开始。TeX 不展开宏 |
| HTML、DOCX | 标准库 html.parser、zipfile 和 XML | HTML 为解析后行，DOCX 为主文档段，表格可能丢失行列关系。图片、批注和公式需另查 |
| PDF | 推荐 [Poppler](https://poppler.freedesktop.org/) 的 pdftotext 和 pdftoppm，Debian/Ubuntu 用 `apt install poppler-utils`。备选 `python3 -m pip install PyMuPDF`，遵守[上游许可](https://pymupdf.readthedocs.io/) | 物理页从 1 计，bbox 为页面左上起算的点坐标。备选读取器无 layout 辅助行 |
| 扫描页、PNG、JPEG、TIFF | 可选 [Tesseract 5](https://github.com/tesseract-ocr/tesseract)，`apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-chi-sim`。环境变量 `PAPER_LANG=chi_sim+eng`，默认 eng | PDF 每份默认最多尝试 3 个少于 65 字符的页面，可用 scan --ocr 0 关闭。混合页、旋转或低质 OCR 需目视复核，不能推断未读内容 |

所有路径相对输入根。多篇论文按路径排序分配 D1、D2 等编号。实际输入不变且读取器相同时可重放。读取配置、版本和来源指纹要一起保存。未授权文件、受限访问、损坏或缺失材料明确列为限制。长文按 doc、section、page、start 分批读，避免一次塞入全本。超长 PDF 的 XML 解析受内存和超时限制，可先按页段提取并保留原页映射。

## 方法与字段字典

1. 从版面框识别跨栏带和左右正文，优先跨栏标题下的左栏，再读右栏。正文按块保存，长块再按行拆。重复页眉页脚保留 margin 标记。标题层级由 Markdown、编号、常见章节词和文档样式生成候选。`headings` 手工标定当前块至下个标题，必要时同时纠正后续子节。另存有表页的物理行候选，避免只按块读出一串脱离模型名的列值。多栏图表、无编号小标题和特殊版式仍需看原页。
2. 以来源锚点连接两个视图。sections 按原顺序列出标题、起始块、关联笔记与排除理由。card 按角色分组，保留条件、状态和来源号。note.id 是作者维护的稳定键，src 是本轮源块键。相同笔记可在多个节下回链。每个证据含 file、doc、section、sid、location、mode、quote、start/end 及可用的 page、bbox、column。start/end 是归一化块内从 0 开始的半开字符区间。NFKC、断行连字符拼接、空白折叠和表格分隔符会改变字形，验证精确公式请看原页。跨版本用文件哈希、页码和短引重定位。
3. 一条笔记至少有 id、role、claim 和证据（未报告项可用 scope）。condition 保留比较口径，why 记录冲突或推断依据，locator 写图表或原页细节，calculation 记录推导，tags 建检索入口，links 串接笔记。额外字段如 sample、metric、unit、transition 可随笔记保存。术语索引按大小写折叠，跨语言、缩写及同义归并由阅读者判断。按问题和研究设计定角色，避免见到字段就填猜测。
4. build 核对来源指纹、ID、短引、数字与百分号、冲突双证、未报告检索范围、链接和常用合同结构。errors 阻止内部 success，review、missing_roles 和 unlinked_sections 需逐项判断。数字检查仅比较已引文本中的数字集合，单位替换、负号语义、跨组调换、因果反转、长块内误配和概述的逻辑错误仍需人工核验。派生值需手算复核。严格 JSON Schema 仅支持部分类型、properties、required、items、enum 和额外键检查。原始 case.json 及任务要求是最终依据。
5. 每批更新生成新的 revision，保留状态与变更描述。用相同材料和读取器重新 scan 后按序回放 revision 文件即可复现。不要在旧案例目录混入新原文。`scan --reset` 会覆盖工作状态和同名输出，复现前另存旧目录。check 返回非零表示还有检查错误，保留 partial 并说明受阻位置。check 不写文件，不能替代人工核对最终定制字段。

| 输出 | 用途 |
|---|---|
| result.json | 案例合同、case_id、主结果、证据和状态。严格禁止额外字段的合同另用附件保留扩展信息 |
| notebook.json | 完整笔记、论文卡、章节顺序、术语索引、材料指纹、限制与变更。适合二次加工 |
| notes.md | 可编辑的阅读顺序、笔记链接和核验短引 |
| index.tsv | 按列筛选角色、状态、别名、条件和来源。导入表格时选 UTF-8 和制表符 |
| audit.json | 最近一次构建的缺口和自动检查结果。手工改动后另跑只读 check |

## 本地验证与适用边界

- 自带示例在相同文本、相同读取器和相同合同下，用一批含错误的笔记检查六类问题，再用更正批次重跑。错引、单边冲突、数字无依据、来源不存在、链接断开、缺检索范围均被拒绝。修订后 7 条笔记关联 7 个锚点。另测修改正文后的 SHA-256 不一致。这项实验测的是校验器。
- 在 Windows Python 3.13 / Poppler 26.09 与 Linux Python 3.12 / Poppler 24.02 上，分别以同样两篇公开 PDF 做局部核验。[Attention Is All You Need](https://arxiv.org/abs/1706.03762) 第 8 页可用 `find '41\.0|41\.8'` 和 `page D1 8 --layout` 复核。该次下载版第 6.1 节与表 2 的 EN-FR 数值不同。普通分块把列值与模型名分开，附加物理行将 Transformer (big) 和两个 BLEU 值放回同一行。单靠这一行仍需核对列名与原图。另一篇 [Deep Residual Learning for Image Recognition](https://arxiv.org/abs/1512.03385) 首页面向左右栏分别核查摘要与引言，两个 Poppler 版本的全篇块数相差 1，因此不应跨环境硬编码块号。
- 额外本地测试涵盖含 35 个顺序标记的多栏排版、加密件拒读、空输入、内嵌中文、严格嵌套合同、失败更新保留旧结果。Linux 扫描测试读到 6 行，未装 OCR 的环境保留缺口。上述探针不代表全文摘要质量。正式质量、效率和增益由平台在同案例、同预算的对照中评定。

若复测其他文献，固定 PDF 哈希、解析器版本、请求数和时限，先封存各条件输出，再盲核相同的关键论断。分别记录章节遗漏、条件缺失、原页回查成功数、误配数、返工轮数和用时。反馈请附软件版本、最小可共享片段、复现命令及期望位置，避免上传受限论文或个人凭据。
