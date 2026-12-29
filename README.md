# 中韩半导体ETF(513310) · 5分钟 KDJ 低位抬升金叉监控

云端自动盯盘提醒，**新手请直接看《新手部署指南.md》**。

- 标的：`sh513310`（中韩半导体ETF华泰柏瑞）
- 周期：5 分钟 KDJ(9,3,3)，新浪财经公开 K 线接口
- 信号：`golden_cross`（正在形成金叉）、`near_golden`（即将形成金叉）
- **核心过滤（用户要求）**：J 线必须从 `< 8` 的深度超卖低位慢慢抬升、最终向上交叉；
  交叉时 J 仍须 `<= 50`，从而排除从高位交叉的假信号
- 提醒：命中后**连续发 10 封邮件，每封间隔 1 分钟**
- 运行时间：仅 A 股交易时段（工作日 9:30-11:30、13:00-15:00）检测新信号；
  进行中的提醒序列不受时段限制，会持续发完
- 手动测试开关：Actions → Run workflow → `send_test_email=true` 立即发一封测试邮件
- 依赖：**仅 Python 3.9+ 标准库**，零第三方依赖

## 判定逻辑

`stockmon/kdj.py`：

1. 计算 5 分钟 KDJ(9,3,3)，K/D 初值 50
2. J 低位抬升过滤 `_find_j_lift` 全部满足才认：
   - 最近 `j_rise_window`(10) 根内 J 曾 `< 8`（`j_low_threshold`）
   - 从低点到当前至少经过 `min_rise_bars`(2) 根（"慢慢"升高，排除单根突刺）
   - 最近 2 根 J 递增、整体上行、无深回撤
   - 交叉时 `J <= j_high_cap`(50)，排除高位交叉假信号
3. 信号：
   - `golden_cross`：前一根 `K <= D` 且本根 `K > D`（带容差处理钝化）
   - `near_golden`：`K < D` 且 `D-K <= near_gap`(2) 且差距收窄、K 上行

## 连发序列

`stockmon/sequence.py` + `config/state.json`：

- 外部定时器 cron-job.org 每分钟触发一次 `repository_dispatch`
- 每次运行最多推进一条：有进行中序列则按间隔发下一条，否则检测信号
- 命中且 `(信号K线时间:类型)` 未处理过 → 启动序列发第 1 条
- 发满 10 条后记入 `done` 去重表，同一交叉不重复启动
- 空闲轮询不写状态文件，避免每分钟提交

## 文件结构

```
├── main.py                     主入口（含 --test-mail 开关）
├── config/config.json          参数配置
├── config/state.json           状态持久化（自动回写）
├── .github/workflows/monitor.yml
├── stockmon/
│   ├── kline.py                5分钟K线抓取
│   ├── kdj.py                  KDJ计算 + J低位抬升金叉判定
│   ├── sequence.py             连发10条状态机
│   ├── trading.py              交易时段守门
│   ├── notifier.py             SMTP/Resend 邮件
│   ├── config.py / clock.py / envutil.py / http.py
├── tests/                      13 项单元测试
├── 新手部署指南.md
└── .env.example
```

## 本地测试

```bash
python -m unittest discover -s tests -v
MAIL_FROM=test@example.com MAIL_TO=me@example.com python main.py --dry-run
MAIL_FROM=test@example.com MAIL_TO=me@example.com python main.py --test-mail --dry-run
python main.py --reset    # 重置提醒状态，便于重新触发测试
```

## 免责声明

以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。
任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。
过往表现不预示未来收益。
