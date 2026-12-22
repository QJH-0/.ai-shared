#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GPU 空闲自动关机监控（autonomous-longrun 的可选组件）。

设计原则：
    - 凭据不落盘：地址/端口/账号/密码只从环境变量读，脚本内无明文。
    - 默认 dry-run：只有显式 --armed 才下发关机。
    - 二次采样确认：单次抖动不关机。
    - 状态持久化：低占用计时写 state.json，进程重启不丢失。
    - 采样失败不累积计时、也不重置计时，只记错误。

环境变量（必填）：
    GPU_HOST, GPU_PORT, GPU_USER, GPU_PASSWORD

环境变量（可选）：
    GPU_LOW_UTIL_PCT       默认 10（利用率低于此值算空闲）
    GPU_IDLE_MINUTES       默认 30（连续空闲多少分钟触发关机）
    GPU_SAMPLE_INTERVAL_SEC 默认 60（采样间隔秒）
    GPU_SHUTDOWN_CMD       默认 "shutdown -h now"；容器/无 systemd 环境无效时，
                           换成平台侧可用的关机命令（如调用厂商 API 的 CLI）。

用法：
    python monitor.py --selftest        # 判定逻辑自测
    python monitor.py --once            # 单次采样诊断，不改状态
    python monitor.py --reset-state     # 清空状态（换服务器/重启后必须）
    python monitor.py --dry-run         # 常驻观察，不关机
    python monitor.py --armed           # 常驻，满足条件时真关机

依赖：pip install paramiko
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    import paramiko
except ImportError:
    sys.exit("缺少 paramiko，请先执行：pip install paramiko")

# ------------------------- 配置区（只从环境变量读） -------------------------
HOST = os.environ.get("GPU_HOST", "")
PORT_RAW = os.environ.get("GPU_PORT", "")
USER = os.environ.get("GPU_USER", "")
PASSWORD = os.environ.get("GPU_PASSWORD", "")

LOW_UTIL_PCT = int(os.environ.get("GPU_LOW_UTIL_PCT", "10"))
IDLE_MINUTES = int(os.environ.get("GPU_IDLE_MINUTES", "30"))
SAMPLE_INTERVAL_SEC = int(os.environ.get("GPU_SAMPLE_INTERVAL_SEC", "60"))
SHUTDOWN_CMD = os.environ.get("GPU_SHUTDOWN_CMD", "shutdown -h now")

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "state.json"
LOG_FILE = BASE_DIR / "monitor.log"
PID_FILE = BASE_DIR / "monitor.pid"
# ---------------------------------------------------------------------------


def _missing_config() -> list[str]:
    missing = []
    if not HOST:
        missing.append("GPU_HOST")
    if not PORT_RAW:
        missing.append("GPU_PORT")
    if not USER:
        missing.append("GPU_USER")
    if not PASSWORD:
        missing.append("GPU_PASSWORD")
    return missing


def _port() -> int:
    return int(PORT_RAW)


def _ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(msg: str) -> None:
    line = f"{_ts()} | {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def _default_state() -> dict:
    return {"low_since": None, "last_util": None, "last_sample": None,
            "last_decision": None, "shutdown_done": False,
            "dry_shutdown_logged": False}


def load_state() -> dict:
    if not STATE_FILE.exists():
        return _default_state()
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        return _default_state()
    for k, v in _default_state().items():
        s.setdefault(k, v)
    return s


def save_state(state: dict) -> None:
    tmp = STATE_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_FILE)


def reset_state() -> None:
    save_state(_default_state())
    log("RESET | 状态已清空 | 换服务器或重启监控前必须执行")


def _connect() -> paramiko.SSHClient:
    missing = _missing_config()
    if missing:
        raise RuntimeError(f"缺少环境变量: {', '.join(missing)}")
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, port=_port(), username=USER, password=PASSWORD,
              timeout=15, allow_agent=False, look_for_keys=False)
    return c


def ssh_sample() -> tuple[dict | None, str]:
    """返回 (sample, error)。sample 含 util / mem_used / mem_total。"""
    c = None
    try:
        c = _connect()
        cmd = ("nvidia-smi --query-gpu=index,utilization.gpu,"
               "memory.used,memory.total --format=csv,noheader,nounits")
        _in, out, err = c.exec_command(cmd, timeout=15)
        stdout = out.read().decode("utf-8", "replace").strip()
        stderr = err.read().decode("utf-8", "replace").strip()
        if not stdout:
            return None, f"nvidia-smi 无输出; stderr={stderr!r}"
        first = stdout.splitlines()[0]
        parts = [p.strip() for p in first.split(",")]
        if len(parts) < 4:
            return None, f"nvidia-smi 输出格式异常: {first!r}"
        return ({"index": parts[0], "util": int(parts[1]),
                 "mem_used": int(parts[2]), "mem_total": int(parts[3])}, "")
    except Exception as e:  # noqa: BLE001 - 需捕获所有 SSH/解析异常
        return None, f"{type(e).__name__}: {e}"
    finally:
        if c is not None:
            c.close()


def ssh_shutdown() -> tuple[bool, str]:
    c = None
    try:
        c = _connect()
        c.exec_command(SHUTDOWN_CMD, timeout=15)
        return True, ""
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"
    finally:
        if c is not None:
            c.close()


def evaluate(state: dict, util: int, now: float) -> tuple[dict, str, float]:
    """纯函数判定：返回 (state, decision, elapsed_low_seconds)。

    decision ∈ {"ACTIVE", "IDLE", "SHUTDOWN"}
    """
    if util >= LOW_UTIL_PCT:
        state["low_since"] = None
        return state, "ACTIVE", 0.0
    if state.get("low_since") is None:
        state["low_since"] = now
    elapsed = now - state["low_since"]
    if elapsed >= IDLE_MINUTES * 60:
        return state, "SHUTDOWN", elapsed
    return state, "IDLE", elapsed


def _fmt_elapsed(sec: float) -> str:
    return f"{int(sec // 60)}分{int(sec % 60)}秒"


def selftest() -> None:
    """判定逻辑自测：正向 + 负向对照 + 边界。"""
    t = 1_000_000.0

    s: dict = {}
    s, d, e = evaluate(s, 0, t)
    assert d == "IDLE" and e == 0.0 and s["low_since"] == t, (d, e, s)

    s2, d2, e2 = evaluate(dict(s), 0, t + IDLE_MINUTES * 60 + 60)
    assert d2 == "SHUTDOWN" and e2 > IDLE_MINUTES * 60, (d2, e2)

    s3 = {}
    s3, d3, _ = evaluate(s3, 0, t)
    s3, d3, _ = evaluate(s3, LOW_UTIL_PCT, t + 10 * 60)
    assert d3 == "ACTIVE" and s3["low_since"] is None, (d3, s3)
    s3, d3, _ = evaluate(s3, 0, t + 10 * 60)
    s3, d3, e3 = evaluate(s3, 0, t + 10 * 60 + 5 * 60)
    assert d3 == "IDLE" and abs(e3 - 5 * 60) < 1e-6, (d3, e3)

    s4 = {}
    evaluate(s4, 0, t)
    s4, d4, _ = evaluate(s4, LOW_UTIL_PCT - 1, t + IDLE_MINUTES * 60)
    assert d4 == "SHUTDOWN", d4

    s5 = {}
    s5, d5, e5 = evaluate(s5, LOW_UTIL_PCT, t)
    assert d5 == "ACTIVE" and e5 == 0.0, (d5, e5)

    s6 = {}
    evaluate(s6, 0, t)
    s6, d6, _ = evaluate(s6, 0, t + IDLE_MINUTES * 60 - 1)
    assert d6 == "IDLE", d6

    print("SELFTEST OK: 正向 / 负向对照 / 边界 全部通过")


def do_once() -> None:
    sample, err = ssh_sample()
    if err:
        log(f"SAMPLE | 失败 | {err}")
        return
    assert sample is not None
    state = load_state()
    state, decision, elapsed = evaluate(state, sample["util"], time.time())
    log(f"SAMPLE | util={sample['util']}% "
        f"mem={sample['mem_used']}/{sample['mem_total']}MiB | "
        f"decision={decision} low={_fmt_elapsed(elapsed)}")


def run(armed: bool) -> None:
    missing = _missing_config()
    if missing:
        sys.exit(f"缺少环境变量: {', '.join(missing)}")
    with open(PID_FILE, "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))
    mode = "ARMED(会关机)" if armed else "DRY-RUN(不关机)"
    log(f"START | mode={mode} pid={os.getpid()} host={HOST}:{PORT_RAW} "
        f"threshold<{LOW_UTIL_PCT}% idle>{IDLE_MINUTES}min "
        f"interval={SAMPLE_INTERVAL_SEC}s")

    state = load_state()
    while True:
        try:
            sample, err = ssh_sample()
            if err:
                log(f"SAMPLE | 失败(不计时) | {err}")
                time.sleep(SAMPLE_INTERVAL_SEC)
                continue
            assert sample is not None
            now = time.time()
            state, decision, elapsed = evaluate(state, sample["util"], now)
            state["last_util"] = sample["util"]
            state["last_sample"] = _ts()
            state["last_decision"] = decision
            log(f"SAMPLE | util={sample['util']}% "
                f"mem={sample['mem_used']}/{sample['mem_total']}MiB | "
                f"decision={decision} low={_fmt_elapsed(elapsed)}")

            if decision == "SHUTDOWN":
                confirm, cerr = ssh_sample()
                if cerr or confirm is None or confirm["util"] >= LOW_UTIL_PCT:
                    shown = cerr if cerr else f"util={confirm['util']}%"
                    log(f"CONFIRM | 未通过({shown}) | 取消本次关机")
                    state["low_since"] = now
                    save_state(state)
                    time.sleep(SAMPLE_INTERVAL_SEC)
                    continue
                log("CONFIRM | 通过 | 连续空闲已达阈值且二次采样仍空闲")

                if armed and not state.get("shutdown_done"):
                    ok, e = ssh_shutdown()
                    if ok:
                        state["shutdown_done"] = True
                        save_state(state)
                        log("SHUTDOWN | 已下发关机命令 | 监控结束")
                        break
                    log(f"SHUTDOWN | 下发失败 | {e} | 下一轮重试")
                elif not armed and not state.get("dry_shutdown_logged"):
                    state["dry_shutdown_logged"] = True
                    log("[DRY-RUN] 满足关机条件，未执行。加 --armed 才会真关机。")

            save_state(state)
        except Exception as e:  # noqa: BLE001 - 常驻进程不允许单轮异常退出
            log(f"LOOP | 异常(已吞掉继续) | {type(e).__name__}: {e}")
        time.sleep(SAMPLE_INTERVAL_SEC)


def main() -> int:
    ap = argparse.ArgumentParser(description="GPU 空闲自动关机监控（可选组件）")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--selftest", action="store_true", help="判定逻辑自测")
    g.add_argument("--once", action="store_true", help="单次采样诊断")
    g.add_argument("--reset-state", action="store_true", help="清空状态文件")
    g.add_argument("--dry-run", action="store_true", help="常驻观察，不关机")
    g.add_argument("--armed", action="store_true", help="常驻，满足条件真关机")
    args = ap.parse_args()

    if args.selftest:
        selftest()
        return 0
    if args.reset_state:
        reset_state()
        return 0
    if args.once:
        do_once()
        return 0
    run(armed=args.armed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
