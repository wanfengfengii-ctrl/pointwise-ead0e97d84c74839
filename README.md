# 社区木作接合辨识练习台

教师用工位测量单录入试件，从具体测量修订制作校样和发行题版。上课时教师按发行号与桌上的试件开练，把学员入口交给学员。学员领卡后提交第一次分类，课后教师用原练习号讲解实领提示和原版判据。

## 启动

需要 Python 3.11，仅使用标准库。运行目录为项目根目录。

```sh
python3 -B -m workbench.application init-demo --db classroom.sqlite3
python3 -B -m workbench.application serve --db classroom.sqlite3
```

打开本机的 `http://127.0.0.1:8000/`。工作台面向可信本机课堂。教师从开练回执单独交付学员链接。省略 `init-demo` 即从空工作台开始。样例初始化与完成标记在一个事务中生效，再运行初始化可找回原样例编号，保留后来录入的内容。

## 操作与计算

1. 录入试件 A 的内宽 12、插片宽 10、目标间隙 [1,2]，记下修订号。A 的间隙 2 毫米等于允许上界，分类为区间内。试件 B 的对应输入为 15、12、[1,2]，间隙 3 毫米，高于区间。
2. 新建题版草稿。候选框每行填写 `试件号 修订号`，卡片框每行填写 `卡号 卡名`。事实框每行填写 `试件号 卡号 字段 值`，例如 `A gap gap 2`。同名卡在各个候选上分别校验。可用事实字段为 `inner_width`、`insert_width`、`lower`、`upper`、`gap`。提示模式 `hint_mode` 可选 `plain`（普通草稿，默认）或 `blind`（保留答案）；保留答案模式下同一试件同一张卡可填多行备选事实，每个备选都须核实。
3. 校样显示实际修订、实测、分类和核对后的卡文。更正形成新草稿号，旧校样提交仍指向原草稿。发行重新核对后冻结原数据。
4. 从发行回执开练。普通领卡每次保存实际卡文，重复领取也进入顺序实录。合法首答与判定同时固定，之后提交可取回原结果。教师在主页输入练习号进入复盘。
5. 将 A 内宽重测为 13 毫米，选择新修订重新发行。新练习用新判据，原练习继续读取原版、实领和首答。

尺寸与间隙均用整毫米。两项宽度为正，区间端点可以为负。间隙为内宽减插片宽，与闭区间比较。分类表单值为 `below`、`within`、`above`。试件号、题版代号、卡号由 1–64 个英文字母、数字、下划线或短横线组成，首位为字母或数字。卡名及题名可使用中文。

## HTTP 表单

POST 请求使用 `application/x-www-form-urlencoded`，成功的新增响应为 201，读取及领取、作答回执为 200。所有回执为 UTF-8 HTML，包含实际业务结果和后续操作入口。编号可在 `revision-id`、`draft-id`、`release-id`、`practice-id` 元素读取。路径中的 `id` 随资源类型变化。

| 方法与路径 | 输入与结果 |
| --- | --- |
| `GET /specimens/new`；`POST /specimens` | 首次登记表单，提交 `specimen_id` 和四个测量字段 |
| `GET/POST /specimens/{id}/measurements` | `inner_width`、`insert_width`、`lower`、`upper`，返回修订和分类，非法测量为 422 |
| `GET /lessons/new`；`POST /lessons` | `lesson_id`、`title`、`hint_mode`、`candidates`、`cards`、`facts`，保存草稿 |
| `GET/POST /lessons/{id}/draft` | 查阅与更正草稿，读取时可用 `draft_id` 定位旧号，提交时带题名、提示模式、候选、卡片和事实 |
| `GET /lessons/{id}/proof`；`POST /lessons/{id}/release` | 校样可指定 `draft_id`，发行必须提交该字段。未知或跨题草稿为 404，事实或证据不齐为 422 |
| `GET /releases/{id}` | 读取冻结题版，未知版为 404 |
| `GET/POST /practice` | 教师提交 `release_id`、`specimen_id`，未知版为 404，版外试件为 422 |
| `GET /practice/{id}`；`POST /practice/{id}/hint` | 浏览练习或提交 `card_id`，未知练习或卡为 404；保留答案模式下首次作答后提交尚未领取的卡为 409 |
| `POST /practice/{id}/answer` | 提交 `choice`，非法分类为 422，合法重交读回首次判定 |
| `GET /reviews/{practice_id}` | 按原号读取实录和判定，待答有明确状态，未知练习为 404 |

422 的测量、发行和答卷以及 404 的领卡均保留原业务状态。事务提交后页面才显示新回执。具有重复表单字段或损坏编码的请求返回 400，非表单 POST 返回 415，过大的表单返回 413。

## 正常回归和演示

```sh
python3 -B check_project.py
python3 -B check_all.py
python3 -B demo.py
```

`check_project.py` 是平台提供的标准原回归入口。`tests` 包包含完整的 `unittest` 套件。`check_all.py` 依次运行原回归与 `check_blind.py` 的本轮联合核验（`--fixtures` 可先核对样例），任一失败即返回非零。演示在临时磁盘库上启动环回服务，通过真实表单核对旧版卡文、首答判据、新版重开后的复盘，以及保留答案模式的实领与复盘，断言成功后输出 `POINTWISE_SCENARIO`。各命令分别运行。
