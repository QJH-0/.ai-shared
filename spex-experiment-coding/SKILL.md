---
name: spex-experiment-coding
description: >
  ConvtasnetTwo（SpEx+ 语音增强）实验的编码与交付规范：按 docs/experiments/<域码>/<域码NN-原编号>_<主题>.md 方案新增或修改实验臂（先读 docs/experiments/README.md），
  覆盖 spex 模块职责、环境变量与身份戳、KD 教师/损失/运行时、deploy/verify_*.py 验收、build_spex_nb.py 重建，
  以及上传清单与服务器运行命令。Use when working in D:/Code/00cursor_code/ConvtasnetTwo on 新增实验臂、按方案编码、
  KD 蒸馏、二值化、教师加载、run_ab_arms、生成 notebook、上传服务器。Triggers: 按方案编码，新增实验臂，
  KD39，KD40，SpExPlus，ConvtasnetTwo，build_spex_nb，run_ab_arms，verify_kd，服务器命令，上传文件，
  实验矩阵，实验文档规范化。
---

# SpEx+ 实验编码与交付

## 0. 适用与硬约束

- 仓库：`D:/Code/00cursor_code/ConvtasnetTwo`。
- 方案：`docs/experiments/<域码目录>/<域码><NN>-<原编号>_<主题>.md`；入口 `docs/experiments/README.md`，论文口径见 `docs/experiments/00_论文实验矩阵.md`。
- **路径约定（2026-11-19 起）**：域码 `P`=协议、`M`=主实验、`Q`=二值化、`K`=蒸馏、`S`=结构、`D`=部署、`AR`=归档。代码/日志注释里的 `docs/experiments/NN` 是旧编号，按 README §6 的旧→新映射查，不要据此新建路径。
- 新增方案先复制 `docs/experiments/01_实验记录模板.md`；文档编号只增不改，臂名（运行目录名）永久冻结。
- 方案是身份、公式、预算、判据和交接的唯一事实源。不改方案未写的机制，不增加验收标准。
- 默认只做 CPU 合成验证。真实数据、GPU/显存、真实收益必须标为未验证，不能用合成回归代替。
- 未经授权不 commit/push、不启动真实训练、不覆盖用户已有改动。
- 旧臂的机制戳、数值路径、产物格式不得漂移；新增字段只在非默认时进入身份。

## 1. 仓库地图

| 路径 | 职责 | 什么时候改 |
|---|---|---|
| `spex/core_constants.py` | 阶段表、位宽、机制标签、解析工具、KD39 常量 | 新增模式/站点/版本常量 |
| `spex/config.py` | `CFG` 数据类（环境变量默认值）、`validate_*`、`act_mech_string`、`act_mech_matches`、`kd39_snapshot` | 新增开关、校验、身份字段 |
| `spex/model_core.py` | 模型结构、二值卷积、A1 激活、ResConv 响应捕获 | 需要新的前向中间量 |
| `spex/losses.py` | 任务损失与各类 KD 损失、响应统计 | 新增监督项 |
| `spex/kd39.py` | `KD39Runtime`（标定/日程/计算/状态）、诊断类 | 新日程、新状态、新诊断 |
| `spex/teacher.py` | S0/S7 教师加载、路径解析、严格校验 | 新教师来源 |
| `spex/train.py` | 阶段循环、KD 接线、manifest、逐轮日志 | 把机制接进训练 |
| `spex/model_spec.py` | 模型规格快照与恢复 | 教师/父模型规格比对 |
| `build_spex_nb.py` | 单源生成两版 notebook、standalone 工具、`CLOUD_ENV_CELL` 臂表 | 新臂、新环境变量 |
| `deploy/run_ab_arms.sh` | 臂分组、开跑前核对、逐臂独立进程执行 | 新组前缀/执行规则 |
| `deploy/verify_*.py` | CPU 验收回归 | 每个新增机制 |
| `deploy/server_setup.sh` | 上传 zip、数据准备、回写/恢复 | 一般不改 |
| `deploy/server_install_deps.sh` | 依赖安装与自检 | 一般不改 |
| `deploy/build_arm_summary.py` | 每臂生成 `summary.json` | 一般不改 |
| `deploy/collect_analysis.py` | 合成 `arms_bundle.json` | 一般不改 |
| `docs/experiments/` | 方案与实测记录（入口 README、矩阵 00、记录模板 01） | 方案修订 |
| `.agent_docs/impl/` | 实现/交付记录 | 每次编码完成 |
| `agent_memory/` | 稳定事实、进度、决策 | 状态变化时 |

生成物：两版 notebook、`deploy/*_standalone.py`、`deploy/collect_analysis.py` 都由 `build_spex_nb.py` 生成，**不要手改**。

## 2. 必须知道的模型与训练事实

**阶段与位宽**（`spex/core_constants.py`）：

| 阶段 | S0 | S1 | S2 | S3 | S4 | S5 | S6 | S7 | S8 | S9 |
|---|---|---|---|---|---|---|---|---|---|---|
| 权重 | 32 | 8 | 4 | 2 | 1 | 1 | 1 | 1 | 1 | 1 |
| 激活 | 32 | 32 | 32 | 32 | 32 | 8 | 4 | 2 | 1 | 1 |

- 消融臂通常 `resume_from_stage=stage8`、`last_stage=stage8`；S8 = W1A1，父权重来自 stage7（W1A2）。
- 默认预算：`train1000`、30 epoch、batch 6 × accum 2 = 等效 12、`SPEX_S8_SOFT_EPOCHS=15`（15 软 + 15 硬）、约 83 次成功更新/轮、30 轮共 2490 次。
- 二值权重走 functional `F.conv1d`；A1 用 `ScaledBinaryActivation`；FP32 保护位默认 `fp32pos="1,2"`。
- `LSQQuantizer` 的 `initialized` 是 buffer（进 `state_dict`），`_init_done` 是普通属性；构造时不初始化，首次前向才调用 `_init_scale`；`lsq_lam=1.0` 表示硬态。
- `act_mech_string('stage7')` 在默认开关下逐字为 `'lsq'`；S8 默认是 `'rsign_homotopy'`。KD39 训练戳只在 `stage8` 追加。
- `act_mech_matches` 会剥掉 `rp_/rr_/ract_/wb_/kd39_` 前缀再比父模型，所以 KD 开关不会阻断父权重匹配。
- `CFG` 是 dataclass，环境变量默认值在 **import 时**求值。改环境变量必须在**新进程**里，不能在同一解释器里 patch。
- 父模型哈希常量 `KD39_PARENT_SHA256 = 1453bf21c0930fbbe25b876930cb75743dde1a1da54d405a0079bc6ab63b44cd`（共同 S7）。

**身份写入规则**（`kd39_snapshot`）：

- `mode`、`coefficient`、`rho`、`version`、`parent_sha256`、`teacher_stage` 总是写入。
- `active_epochs` 只在 != 30 时写入（WS 的 15 轮才进身份）。
- wave/sakd 只写 `wave={weighting, scale_weights}` + `teacher_stage`，不写 `layers/eps`。
- response 只写 `layers` + `response={capture, capture_version, reference}`，不写 `eps`。
- 其他模式写 `layers/eps`；`relation_pool` 只在 relation 模式写入。
- 新增字段遵循同一原则：**默认值不写**，否则旧臂机制戳会漂移。

## 3. 新增实验臂的改动链

### 3.1 读方案，先列三张表

从方案中抽出：

1. 实现范围：要改的文件/模块，以及「已有记录」与「本轮新增」的分界。
2. 验收条款：每条对应一个测试用例，包含拒绝路径。
3. 运行交接：种子、臂清单、预算、主终点、回传物。

旧通过记录不能作为新增项的证据；本轮没重跑就不能引用。

### 3.2 常量与配置

- 新模式的枚举、站点、版本、参考政策放 `core_constants.py`，用不可变常量（tuple/str/int）。
- 在 `CFG` 增加字段，环境变量名统一 `SPEX_<组>_<字段>`；数值解析优先复用 `_env_kd39_float/_env_kd39_int/_env_strict_choice`。
- 在 `validate_kd39()`（或对应校验函数）里加组合约束：未定义组合必须硬失败，例如 stage7 与 15 轮不能同时出现；非 wave 不允许改教师阶段/有效轮次。
- 把决定监督含义的字段接进 `kd39_snapshot()`；只在非默认时写。

### 3.3 损失

- 教师输入先 `detach()`，学生保持连通；`loss.requires_grad` 必须为真。
- 入口做形状、层集合、有限值校验；分母统计必须来自冻结状态，不能每步重算。
- 新增响应类损失时，用**实际中间量**，不要用输出差近似（见 §7）。
- 返回 `(loss, stats)` 时，`stats` 要能支撑诊断与判读（每层贡献、选中比例、教师误差等）。

### 3.4 运行时（日程/标定/状态）

- 日程用 `active_for(epoch)` 与 `effective_coefficient(epoch)`；关闭期返回 0，且**不建图、不跑探针**。
- `raw KD` 在关闭期记 `None`（不是 0），并记录 `active=False`、`effective_coefficient=0`。
- 标定只在训练前做一次；数据依赖统计（如 `v_l`）存入训练状态与标定文件，恢复时不重算。
- `state_dict/load_state_dict` 必须拒绝跨策略恢复（错误 mode/教师/父哈希/时窗/站点顺序）。
- 需要临时改全局 RNG/模型状态时，用 try/finally 或 `kd39_preserve()` 恢复。

### 3.5 教师

- S0 教师保持原有严格闸，不要放宽。
- S7 教师要求：文件完整 SHA 等于声明父哈希；`ModelSpec` 逐字段等于当前 stage7 构造；strict load 前后 state 哈希一致；LSQ 全部 `initialized==1` 且 `lsq_lam=1.0`；FP32 位置/块逐项相等；冻结 + eval；RNG 恢复；禁止 latest 兜底。
- 只允许 stage7 教师或 stage0 教师，不做隐式回退。
- KD39 自己解析教师路径时，不要把它重新塞回「必须有 S0 教师」的旧条件，否则 P2 这类臂会因缺 stage0 误失败。

### 3.6 前向捕获（若需要中间量）

- 在产生该量的位置、**任何后续相加/旁路之前**捕获。
- 三个 `sconv` 分支（32 位、packed、functional）都要覆盖。
- 只在 `torch.is_grad_enabled() or _kd_capture_force` 时捕获；教师 eval/no_grad 需要捕获时显式设 `_kd_capture_force`。
- 只捕获选定站点；消费后清空（`_captured_res=None`、`_kd39_responses=None`），`finally`/eval 路径也要清。
- 不开启捕获时，前向输出与 `state_dict` 必须完全不变。

### 3.7 train.py 接线

- 阶段开始时按 `cfg` 构建教师与运行时；`_kd39_on(stage_name)` 只对 stage8 为真。
- 每轮把**当前 epoch** 传给运行时，由日程决定是否启用；关闭期不得进入 KD 分支。
- 记录逐轮证据：`active`、`effective_coefficient`、原始损失、加权损失、诊断量。
- manifest 写教师路径/阶段、父哈希、机制戳、`kd39_state_identity`；教师路径与加载共用同一个解析函数。
- 教师/校准创建前后恢复 RNG 与学生 buffer，保证六臂首批数据流一致。

### 3.8 臂表与环境变量（`build_spex_nb.py`）

`CLOUD_ENV_CELL` 里的 `AB_ARMS` 每臂是一个 dict。常用键：

| 键 | 含义 |
|---|---|
| `exp` | 输出目录名 |
| `seed` | 起点目录 |
| `epochs` | 本阶段轮数 |
| `rerun` | 声明式重跑阶段；`None` 表示按断点续跑 |
| `stage` / `laststage` | 起跑阶段 / 阶段上界 |
| `copyonly` | 只复制种子的哪些阶段目录 |
| `kd39` | KD 模式（`control/wave/sakd/response/...`） |
| `kd39stage` / `kd39epochs` / `kd39pool` | 教师阶段 / 有效轮次 / relation 池 |
| `fp32pos` | FP32 保护位 |
| `s8soft` | 软→硬切换轮次 |
| `data` | `train1000` / `full` |
| `cveval` / `cvevalstart` / `cvevallimit` | 确认集与窗口 |
| `finaleval` | 是否跑最终 test（KD40 为 0） |
| `devnodes` | 开发节点 |
| `pin` | 钉死默认关闭项，防止环境变量残留 |

改动要点：

- 每臂先清空 `SPEX_KD39_*`，再按臂表写入；未声明的开关不能继承父 shell/同 kernel 的残留。
- `pin=1` 的臂要显式钉死所有关闭项（旧 KD、ref_rot、spec_kd、xref、机制开关等）。
- `copyonly` 不仅过滤 `checkpoints/<stage>/`，还要剔掉种子**根级**的扁平 `<stage>_best.pt`，否则扁平兜底会读到种子的旧 S8。
- 需要种子检查点的臂，在 cell 里显式检查并给出缺文件错误。
- 臂名必须匹配 runner 的解析正则：`[A-Z][A-Za-z0-9_-]*`。

### 3.9 runner 分组（`deploy/run_ab_arms.sh`）

- 新前缀要在 `case "$ARM_GROUP" in` 里单独收口，避免与同首字母的旧组互相吞并。
- 在默认分组循环里加排除，防止新臂混进 `all`/`abl`/旧组。
- 用 `ARM_GROUP=<组> bash run_ab_arms.sh --list` 验证六臂顺序；用 `--list-seeds` 核对起点。
- 已完成的臂不能整组重跑：开跑前核对会因为「续训点与种子起点不一致」直接失败。要续跑就点名，或只跑剩余臂。

## 4. 验收脚本规范

- 命名：`deploy/verify_<组>_<特性>.py`，例如 `verify_kd40_ws.py`、`verify_kd40_ar.py`。
- 纯 CPU、stdlib + torch，不依赖 GPU/真实数据；`unittest` 或带 `main()` 的普通脚本均可。
- 可复用既有基类与工具：
  - `verify_kd39_integration.IntegrationTests`（小模型、batch、`RecordingAdam`、`epoch`）
  - `verify_kd39_training.RuntimeTests`
  - `verify_ab_arms.make_work/run_cell/clear_spex_env/arm_field/arm_rerun`
- 注意 import 顺序：基类会在 `spex.config` 导入前设置 `SPEX_EXP_DIR`；先导入基类，再导入 `spex.*`。
- 每个机制至少覆盖：
  1. 正例（公式数值、梯度方向、窗口边界）。
  2. 关闭态等价（与 task-only 的 loss/梯度/一次更新一致）。
  3. 拒绝路径（错误哈希、阶段、位宽、形状、未初始化、跨策略恢复、缺失元数据）。
  4. 状态不漂移（保存/恢复后统计与输出一致）。
  5. 旧路径回归（默认组合的机制戳与数值路径不变）。
- 测试里构造可训练张量要显式 `requires_grad_(True)`，否则会触发「与学生图断开」。
- 涉及 LSQ 的模型，先做一次 warm-up 前向再快照 `state_dict`，否则首帧初始化的 `initialized` buffer 会造成假差异。
- 需要检查「哪些模块是 LSQQuantizer」时按类型过滤，不要按参数名猜。

全量回归（每轮改完都跑）：

```bash
cd D:/Code/00cursor_code/ConvtasnetTwo
python deploy/verify_kd39_config.py
python deploy/verify_kd39_loss.py
python deploy/verify_kd39_teacher.py
python deploy/verify_kd39_training.py
python deploy/verify_kd39_integration.py
python deploy/verify_kd39_merged.py
python deploy/verify_kd39_runner.py
python deploy/verify_kd40_loss.py
python deploy/verify_kd40_runtime.py
python deploy/verify_kd40_ws.py
python deploy/verify_kd40_ar.py
python deploy/verify_kd40_p2.py
python deploy/verify_kd40_runner.py
```

## 5. 构建与产物

```bash
cd D:/Code/00cursor_code/ConvtasnetTwo
python build_spex_nb.py          # 退出码 0 且每个产物 compile gate PASS
sha256sum "SpExPlus渐进位宽量化双教师蒸馏训练.ipynb" \
          "SpExPlus渐进位宽量化双教师蒸馏训练_服务器版.ipynb" \
          deploy/run_ab_arms.sh
```

- 构建后会重写两版 notebook、`deploy/diag_cross_ref_standalone.py`、`deploy/diag_quant_cost_standalone.py`、`deploy/z0_capacity_fit_standalone.py`、`deploy/collect_analysis.py`。
- 源码改动后**必须重建**，再跑依赖生成物的 verifier；旧哈希不能冒充新构建。
- 构建前若改过 `build_spex_nb.py`，先确认两版 notebook 的 cell 数（Kaggle 6、云 8）与编译门禁。

## 6. 交付：上传清单与服务器命令

### 6.1 上传文件（全部平铺到 `/root/rivermind-fs/`）

| 文件 | 必要性 |
|---|---|
| `SpExPlus渐进位宽量化双教师蒸馏训练_服务器版.ipynb` | 必需 |
| `run_ab_arms.sh` | 必需，**唯一的实验臂 sh**：`smoke`/`full` 串行（RC1→PKD→QCA→HIB）+ 逐臂点名；必须与 notebook 同一次构建 |
| `probe_pkd_calibration.py` | 必需（PKD 探针闸门） |
| `probe_a1_calib_drift.py` | 必需（QCA 探针闸门） |
| `server_install_deps.sh` | 必需（notebook 第 2 格相对路径调用） |
| `server_setup.sh` | 必需（数据准备/回写） |
| `build_arm_summary.py` | 强烈建议（否则没有 `summary.json`，只 WARN） |
| `collect_analysis.py` | 可选（`arms_bundle.json`） |
| `pack_smoke_logs.sh` | 可选（把 smoke 日志打包成一个 tgz 下载；不上传也能手敲 tar） |

**日志分目录（2026-12-09）**：`bash run_ab_arms.sh smoke` 的全部臂日志落到 `$FS_ROOT/logs/smoke_logs/smoke_<ts>/`（逐臂通过继承 `LOG_DIR`），`full` 仍落 `$FS_ROOT/logs/ab_logs`。失败时整个 smoke 文件夹打包下载即可一次修复；本地接收目录 `ConvtasnetTwo/logs/smoke_logs/`。

**已删除的历史实验臂 sh（2026-12-08，不要再上传）**：`all_serial.sh`（编排并入 `run_ab_arms.sh`）、`p0p1_serial.sh`、`rc1_pkd_qca_serial.sh`、`rc1_pkd_serial.sh`、`run_ab_arms_batched.sh`。环境/数据脚本（`server_install_deps.sh`、`server_setup.sh`）不动。

每次改完代码只需重传：改 `spex/` 或 `build_spex_nb.py` → 服务器版 notebook；改实验臂编排/分组/闸 → `run_ab_arms.sh`。

Kaggle 版 notebook、`verify_*.py`、standalone 诊断脚本不上传。

### 6.2 种子要求

- 路径：`/root/rivermind-data/exp_w1a1_S9_seed/checkpoints/`。
- 必需：`stage0/stage0_best.pt`（S0 教师）、`stage7/stage7_best.pt`（共同 S7 父权重）。
- 共同 S7 完整 SHA 必须等于 `1453bf21c0930fbbe25b876930cb75743dde1a1da54d405a0079bc6ab63b44cd`。
- S0 教师哈希前缀历史值为 `614de5a155fa`，只作旁证；以方案为准。
- 种子不存在时按 31 号方案（`docs/experiments/40_蒸馏/K12-31_后置精修蒸馏方式筛选.md`）把 `exp_w1a1_ZF_final_full` 整目录改名，不要复制。

### 6.3 服务器命令

```bash
cd /root/rivermind-fs

# 覆盖确认、行尾、哈希
ls -l *.ipynb *.sh build_arm_summary.py collect_analysis.py
sed -i 's/\r$//' *.sh
sha256sum "SpExPlus渐进位宽量化双教师蒸馏训练_服务器版.ipynb" run_ab_arms.sh

# 依赖与数据自检
bash server_install_deps.sh --check
bash server_setup.sh --check
nvidia-smi

# 种子检查
ls -l /root/rivermind-data/exp_w1a1_S9_seed/checkpoints/stage0/stage0_best.pt \
      /root/rivermind-data/exp_w1a1_S9_seed/checkpoints/stage7/stage7_best.pt
sha256sum /root/rivermind-data/exp_w1a1_S9_seed/checkpoints/stage7/stage7_best.pt

# 臂表与空跑
ARM_GROUP=KD40 bash run_ab_arms.sh --list
DRY_RUN=1 ARM_GROUP=KD40 bash run_ab_arms.sh

# 正式运行
ARM_GROUP=KD40 bash run_ab_arms.sh
```

常用变体：

```bash
AUTO_BACKUP=1 ARM_GROUP=KD40 bash run_ab_arms.sh   # 每臂跑完回写文件存储
KEEP_GOING=1 ARM_GROUP=KD40 bash run_ab_arms.sh    # 一臂失败继续
bash run_ab_arms.sh KD40-AR                         # 单臂
```

风险优先时先单跑最不确定的臂（例如 P2），通过后再点名跑其余臂；**不要**再整组跑，否则已完成臂会让开跑前核对报错。

**当前批次（2026-12-08，RC1→PKD→QCA→HIB）**：同一脚本的两个参数、分两次调用——

```bash
cd /root/rivermind-fs
bash run_ab_arms.sh smoke   # 18 臂 × 24 条 × 每段 2 轮；全过才归档到 _smoke/all_smoke_<ts>/
bash run_ab_arms.sh full    # 归档后正式训练（RC1 full → PKD 探针 → PKD → QCA → HIB）
```

`smoke` 编排已从 `all_serial.sh` 并入本脚本，RC1 由脚本自调用（`SPEX_STAGE_EPOCH_MAP` 把六段压到 2 轮），不再依赖 `p0p1_serial.sh`。

### 6.4 产物与回传

- 日志：`/root/rivermind-data/ab_logs/<RUN_ID>_<臂名>.log`。
- 每臂：`/root/rivermind-data/exp_w1a1_<组>_<臂>/`，含 `checkpoints/stage8/`、`summary.json`、`analysis_bundle.json`、`kd39_calibration.json`、`ab_arm_manifest_stage8.json`。
- 回传：原始日志、`summary.json` / `arms_bundle.json`、校准与诊断、开发节点与主终点逐条结果、父/教师/源码/数据指纹。
- 交付说明固定包含：结果与关键决策、变更文件、实际命令与退出码、产物 SHA-256、未验证项与风险、是否沉淀 Skill。

## 7. 真实踩过的坑

1. **在运行时 patch `os.environ` 不改变 `CFG` 默认值**：默认值在 import 时求值，必须用子进程测环境变量。
2. **损失测试张量没有 `requires_grad`**：会报「与学生图断开」，不是实现错误。
3. **LSQ 首帧会初始化 `initialized` buffer**：捕获前后比对 `state_dict` 要先 warm-up。
4. **`act_mech='lsq'` 是 stage7 的正确值**：拿它当拒绝用例会误判；用 `lsq+blockskip_prev` 这类非法值。
5. **只有 `a_quant_*` 是 `LSQQuantizer`**：按参数名找 `*.initialized` 会选到非 LSQ 模块。
6. **runner 的解析器会列出 notebook 里所有臂**：按组过滤，不能直接 `set(records)` 全量比对。
7. **教师路径解析读模块级 `EXP_DIR`**：合并 notebook 测试要 patch 模块全局，不是 exec 命名空间。
8. **`copyonly` 必须同时过滤根级 `<stage>_best.pt`**：否则扁平兜底会读到种子的旧 S8，触发机制守卫。
9. **KD39 分支自己解析教师**：不要把它重新塞进「必须有 S0 教师」的条件，否则 P2 因缺 stage0 误失败。
10. **`stage=` 缺省是 stage8，`laststage` 必须钉住**：否则 S9 加入链尾后消融臂会多跑 30 轮。
11. **WS 恢复后的 epoch 才是日程依据**：不能假定从 E0 重跑，也不能强制重置日程。
12. **臂间环境变量会泄漏**：先清 `SPEX_KD39_*`，再用 `pin=1` 钉死关闭项。
13. **输出差不能代替实际中间量**：ResConv 为零时 `output-input` 仍可能非零，必须捕获 `x+res` 之前的 `res`。
14. **旧快照字段会漂移**：`teacher_stage` 历史默认总在快照里；新增默认字段不要无条件写入。

## 8. 完成检查清单

- [ ] 方案每条实现项已映射到具体文件与函数。
- [ ] 新字段只在非默认时进入身份；旧默认组合的机制戳未变。
- [ ] 新增验收覆盖正例、关闭态等价、拒绝路径、状态恢复。
- [ ] 旧组回归全部通过，不只是新增脚本。
- [ ] `python build_spex_nb.py` 退出码 0，产物已重建。
- [ ] 记录真实 SHA-256，未使用旧哈希。
- [ ] 交付记录写清未验证项（真实检查点、GPU、收益、服务器实跑）。
- [ ] 给出上传文件清单与服务器命令。
- [ ] 未授权不 commit/push，不启动真实训练。
