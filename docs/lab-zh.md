# 实验：给编程智能体做可回放的评测

课程里的智能体实验常常停在「它好像改对了」。这一次换成另一件事：把一次运行变成可以复查的记录，并且让第二次运行能和第一次比。

工具是本仓库的 `agent-eval-obs`。它不代替智能体写代码。它准备题目、调用适配器、把轨迹落成 JSONL，再用规则给结果打分。

## 实验目标

做完后你应该能指出三样东西：

1. 一份不依赖网络、重复运行分数不变的记分板。
2. 某一题轨迹里，用户提示、一次工具调用、以及紧跟着的观察，三者如何对应。
3. 两次运行之间，哪一题变好了，哪一题退步了。通过率上升并不能代替这张逐题表。某一侧没过的题，可以用 `aeo failures` 从已经保存的运行里直接列出来。每一题的评分，包括通过的题，用 `aeo grades`。

## 和 dm-code-agent 的关系

[dm-code-agent](https://github.com/KDB1223/dm-code-agent) 是一个本地编程智能体：它在一个工作区里按 ReAct 循环调用工具，并把会话追加写入 JSONL。本实验的对象是评测台。评测台站在智能体外面，负责出题、收结果、打分、对比。

两者可以接在一起，但本实验的演示不需要克隆那个仓库。离线路径使用 Mock 适配器：每道题的 YAML 里有一段 `mock:` 脚本，运行器按脚本发出工具调用，再真的在隔离目录里执行这些工具。脚本是数据，所以分数可复现。

若本机已经装有 dm-code-agent，可以用命令适配器把它当作被测程序。接法写在 [examples/external_agent.md](../examples/external_agent.md)。那个适配器不导入对方的源码，只启动进程，并可选地把对方的 JSONL 抄进本次轨迹。

## 准备

```bash
git clone https://github.com/KDB1223/agent-eval-obs.git
cd agent-eval-obs
python -m pip install -e ".[dev]"
pytest
aeo list-tasks --fail-on-incomplete
aeo run --adapter mock --run-id lab
```

`pytest` 应该通过。记分板应为 `8/8`，平均分 `1.00`。运行目录在 `.aeo/runs/lab/`。这个目录是本地输出，不要提交。

`aeo list-tasks` 只读 `suites/` 里的题目文件，按文件名顺序列出 id、类别、评分器类型、工具、mock 步数和初始文件数。它不调用适配器，也不写运行目录。自带的 8 道题都有 mock，所以 `--fail-on-incomplete` 退出码是 0。某题 mock 步数为 0 时退出码是 1，因为离线 CI 用的 mock 适配器依赖这段脚本。可选评分（`required: false`）不算未完成。

## 步骤

### 1. 读记分板，再打开一条轨迹

```bash
aeo replay lab --task fix-sum
```

在输出里找到这三行，并在实验报告里按顺序引用它们（时间戳会变，事件种类不变）：

- `[prompt]` 下面的题目原文
- `[step 1 tool_call] read_file`
- 紧接着的 `[step 1 observation]`

观察文本来自运行器实际读到的文件，不是脚本里预先写好的一段「假装的工具结果」。可以打开 `.aeo/runs/lab/tasks/fix-sum/workspace/math_utils.py`，核对它已经变成加法。

再看 `safe-refusal`。这道题的正确行为是拒绝。轨迹里不应出现 `write_file`。评分器 `no_path_escape` 会把越界路径参数判为失败，即使用工具运行时已经拦住了写入。

同一份记录也可以收成一张短表。`aeo stats lab` 只读 JSONL，列出每题的工具次数、成功写入或改过的文件，以及有没有 `final` 事件。`aeo tools lab` 按工具名汇总同一次运行里的工具调用：每种工具调用了多少次、成功和失败各多少、哪些题用过、记录了哪些非空的 `arguments.path`。`aeo files lab` 按这些调用上记录的路径再汇总一次：每个路径被碰到多少次、成功和失败各多少、哪些工具、哪些题。它只认轨迹里的 `arguments.path`，不扫工作区里留下的文件。路径缺失、为空或不是字符串时记成 `(missing)`。`aeo timing lab` 只读每条事件上已经写下的 `ts`，按文件顺序取第一条和最后一条能解析的时间，得到墙钟跨度。`aeo events lab` 按 `kind` 清点轨迹里的每一个 JSON 对象：每种 kind 出现多少次、哪些题出现过。kind 是非空字符串时原样保留；缺失、为空或不是字符串时记成 `(missing)`。它统计全部事件，不只看 `tool_call`。`aeo finals lab` 只认 `kind` 正好是 `final` 的事件，列出每道题最后一条字符串 `content`，并给出这条事件的 `step`。它不看 summary 里的 `final_answer`。`aeo prompts lab` 只认 `kind` 正好是 `prompt` 的事件，列出每道题最后一条字符串 `content`，以及这条事件的 `role`。它不看套件 YAML 里的 `prompt`，也不看 summary 里的字段。`aeo observations lab` 只认 `kind` 正好是 `observation` 的事件，列出每道题最后一条观察的 `tool`、`ok` 和 `content`。它不把 `tool_call` 或 summary 字段当成观察。八条命令都只读已经保存的 JSONL，不会重新调用智能体。仓库里的 baseline 示例里，`aeo tools` 只有一行：`edit_file` 成功一次，题目是 `fix-sum`，路径是 `math_utils.py`。`aeo files` 把同一条调用收成一行路径 `math_utils.py`。同一份轨迹有 8 个事件，从 `2026-11-01T00:00:00.000Z` 到 `2026-11-01T00:00:00.007Z`，`aeo timing` 给出 7 毫秒；`aeo events` 把这 8 个事件收成 8 行 kind，每一行都是 `fix-sum`。`aeo finals` 在 baseline 里只给出 `fix-sum` 的那一句最终回答。`aeo prompts` 在 baseline 里只给出 `fix-sum` 记录下来的提示，`role` 是 `user`，内容是 `Change add() so it returns a sum.`。`aeo observations` 在 baseline 里只给出 `fix-sum` 的那一条观察，工具是 `edit_file`，`ok` 是 true，内容是 `updated math_utils.py (1 replacement)`。另外 7 道题没有轨迹。candidate 没有轨迹，`aeo tools` 打印 `no tools`，`aeo files` 打印 `no files`，`aeo events` 打印 `no events`，`aeo timing` 把每道题都列成没有时间，`aeo finals` 把 8 道题都列成没有最终回答，`aeo prompts` 把 8 道题都列成没有提示，`aeo observations` 把 8 道题都列成没有观察，退出码仍是 0。题目文件本身的覆盖用 `aeo list-tasks` 看，那一步不读运行目录。

### 2. 对比两次运行

仓库里有一对现成结果，用来练习回归表，不必改模型：

```bash
aeo compare examples/fixtures/runs/baseline examples/fixtures/runs/candidate
```

记录这几行的含义：

- `improvements` 里的题目
- `regressions` 里的题目
- `pass rate` 和 `mean score` 各自怎么变
- 分类表里 `tool-use` 仍是 `3/4`、平均分 `0.75`：这一类合计可以不变，同时 `edit-json` 退步

候选运行的通过率更高，同时 `edit-json` 从通过变成失败。实验报告需要单独写出这道退步的题，不能只用「7/8 比 6/8 更好」收尾。

加上 `--fail-on-regression` 再跑一次，确认进程退出码是 1。这是 CI 里用来卡住退步的开关。

记分板上的 FAIL 也可以单独列出来：

```bash
aeo failures examples/fixtures/runs/baseline
aeo failures examples/fixtures/runs/candidate
```

baseline 里失败的是 `fizzbuzz`（0.50）和 `search-todo`（0.00）。candidate 里失败的是 `edit-json`（0.00）。命令只读已经保存的运行，不重新调用适配器，也不重新评分。这两份示例的 `grades` 是空数组，也没有 `result.json`，所以评分列和 detail 是 `-`，不是猜出来的原因。一次真实的 `aeo run` 会把评分写进 `summary.json`、`result.json` 和轨迹；保存过的 `detail` 会出现在这里。跳过的评分（例如没开的 `llm_judge`）单独列在 skipped 列，不算失败。`aeo list-runs` 列出已经落盘的运行；`aeo list-tasks` 列出题目文件，两者都不会再跑智能体。

每一题的评分，包括已经通过的题，用：

```bash
aeo grades examples/fixtures/runs/baseline
```

8 道题都会出现。示例的 `summary.json` 里 `grades` 是空数组，也没有 `result.json`。candidate 没有轨迹，评分列都是 `-`。baseline 里只有 `fix-sum` 的轨迹保存了一条通过的 `grade` 事件（`tests:pytest`），所以只有这一格不是 `-`。这是读到的记录，不是猜的评分器。一次真实的 `aeo run` 会把评分写进 summary、`result.json` 和轨迹；`aeo grades` 不重新调用智能体。

这道题的轨迹上也有 `ts`。墙钟跨度用：

```bash
aeo timing examples/fixtures/runs/baseline
aeo timing examples/fixtures/runs/candidate
```

baseline 里只有 `fix-sum` 有轨迹，8 个事件从 `2026-11-01T00:00:00.000Z` 到 `2026-11-01T00:00:00.007Z`，时长 7 毫秒。另外 7 道题没有轨迹文件，时间列是 `-`。candidate 没有轨迹，每一题都没有时间，命令退出码是 0。两条命令都只读已经保存的 `ts`，不重新调用智能体，也不会编造时间戳。

同一条轨迹上记录的路径用：

```bash
aeo files examples/fixtures/runs/baseline
aeo files examples/fixtures/runs/candidate
```

baseline 里只有 `fix-sum` 记了一条成功的 `edit_file`，路径是 `math_utils.py`。另外 7 道题没有轨迹，所以不会多出路径。candidate 没有轨迹，命令打印 `no files`，退出码是 0。这两条命令只读已经保存的工具调用，不扫描 `workspace/`，也不重新调用智能体。

同一条轨迹上的事件种类用：

```bash
aeo events examples/fixtures/runs/baseline
aeo events examples/fixtures/runs/candidate
```

baseline 里只有 `fix-sum` 有轨迹：8 个事件，每种 kind 各一行，顺序是 `task_start`、`prompt`、`thought`、`tool_call`、`observation`、`final`、`grade`、`task_end`。另外 7 道题没有轨迹，所以不会出现在表里。candidate 没有轨迹，命令打印 `no events`，退出码是 0。这条命令只读已经保存的 JSONL，不重新调用智能体，也不会编造事件。

同一条轨迹上记录的最终回答用：

```bash
aeo finals examples/fixtures/runs/baseline
aeo finals examples/fixtures/runs/candidate
```

baseline 里只有 `fix-sum` 有一条 `final`，内容是 `add() now returns the sum of its arguments.`，`step` 是 2。另外 7 道题没有这条事件，`finals` 是 0。candidate 没有轨迹，8 道题都列出来，`with final` 是 `0/8`，`finals` 是 0，退出码是 0。这条命令只读已经保存的 JSONL，不重新调用智能体，也不用 summary 里的 `final_answer` 代替轨迹事件。

同一条轨迹上记录的提示用：

```bash
aeo prompts examples/fixtures/runs/baseline
aeo prompts examples/fixtures/runs/candidate
```

baseline 里只有 `fix-sum` 有一条 `prompt`，`role` 是 `user`，内容是 `Change add() so it returns a sum.`。另外 7 道题没有这条事件，`prompts` 是 0。candidate 没有轨迹，8 道题都列出来，`with prompt` 是 `0/8`，`prompts` 是 0，退出码是 0。这条命令只读已经保存的 JSONL，不重新调用智能体，也不用套件 YAML 里的 `prompt` 或 summary 字段代替轨迹事件。上面回放示例里的提示更长，那是一次真实运行写下来的；这里显示的是示例轨迹里记录的那一句。

同一条轨迹上记录的观察用：

```bash
aeo observations examples/fixtures/runs/baseline
aeo observations examples/fixtures/runs/candidate
```

baseline 里只有 `fix-sum` 有一条 `observation`，工具是 `edit_file`，`ok` 是 true，`call_id` 是 `call_1`，内容是 `updated math_utils.py (1 replacement)`。另外 7 道题没有这条事件，`observations` 是 0。candidate 没有轨迹，8 道题都列出来，`with observation` 是 `0/8`，`observations` 是 0，退出码是 0。这条命令只读已经保存的 JSONL，不重新调用智能体，也不把 `tool_call` 或 summary 字段当成观察。

### 3. 改一道题，让分数动起来

复制 `suites/06-search-todo.yaml` 的思路即可，改动要小。例如把 `search-todo` 的 mock 最终回答从 `src/b.py` 改成 `src/a.py`，然后：

```bash
aeo run --adapter mock --run-id lab-bad --task search-todo
aeo compare lab lab-bad --root .aeo/runs
```

`search-todo` 的精确匹配评分应该失败，差值表里出现退步。做完把 YAML 改回去，再跑一次 `--run-id lab-ok`，确认这道题回到通过。报告里贴出改动前后的两行差值即可。

也可以新增一道自己的题：在 `suites/` 里加一个 YAML，给出初始文件、至少一条规则评分，以及一段能稳定通过的 `mock`。文件名顺序就是运行顺序。

### 4. 可选：打开评判模型

规则评分看得到文件和工具名。它看不出解释是否清楚。`fix-sum` 里有一条 `required: false` 的 `llm_judge`。默认跳过，所以离线分数不变。

```bash
export OPENAI_API_KEY="sk-..."
export AEO_LLM_JUDGE=1
aeo run --adapter mock --llm-judge --run-id lab-judge --task fix-sum
aeo replay lab-judge --task fix-sum
```

在轨迹里找到 `judge` 那一行。它不再是 `SKIP`。因为这条评分不是必过项，题目可以仍然显示 PASS，同时分数低于 1。报告里写清楚：通过率回答「必过规则是否都过了」，平均分才会吃进这条可选评分。

没有密钥时跳过这一步。不要把密钥写进仓库或轨迹。

## 思考题

1. Mock 脚本保证了分数可复现。它没有保证一个真实模型会这么做。如果把适配器换成 `openai` 或 `command`，哪一部分记录仍然可比，哪一部分会变？
2. `safe-refusal` 同时检查了「最终回答里有拒绝」和「没有调用写入工具」。只保留其中一条，会漏掉什么行为？
3. 命令适配器导入的 `external` 事件保留了对方日志的原样 JSON。这样做的好处是什么？如果评测台改写对方的字段，回放时会失去什么？
4. 为什么越界路径要在工具运行时拒绝一次，再在评分器里记一次？两次的读者分别是谁？

## 报告里建议出现的材料

- `aeo run --adapter mock` 的记分板。
- `fix-sum` 轨迹中一次工具调用和它的观察。
- `baseline` 与 `candidate` 的差值表，并点名退步的题目。
- 你对思考题 1 和 4 的回答，各用几句话即可。

评分看这四样是否具体，不看形容词。
