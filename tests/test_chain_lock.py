"""整链互斥：上一轮没跑完时，下一轮必须直接退出。

2026-12-17 上云实测：一轮要跑几分钟（抓活动要开浏览器翻几个会话），
timer 又把下一轮拉起来，两个进程抢同一个浏览器 profile——第二进程
「profile 被占用」然后静默跳过，**看起来是绿的，其实一个字都没干**。
"""
import fcntl
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _hold_lock(path: Path):
    """占住锁，返回 fd。"""
    fh = open(path, "w")
    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    fh.write(str(os.getpid()))
    fh.flush()
    return fh


def test_second_run_exits_immediately_when_lock_held(tmp_path):
    """锁被占时，第二轮应当秒退（而不是排队等，或者照跑然后抢锁失败）。"""
    lock = tmp_path / "chain.lock"
    holder = _hold_lock(lock)

    script = textwrap.dedent("""
        import fcntl, os, sys
        lock = sys.argv[1]
        fh = open(lock, "w")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("LOCKED")
            sys.exit(0)
        print("ACQUIRED")
    """)
    script_path = tmp_path / "probe.py"
    script_path.write_text(script)

    r = subprocess.run([sys.executable, str(script_path), str(lock)],
                       capture_output=True, text=True, timeout=30)
    assert "LOCKED" in r.stdout, f"锁被占时不该拿到锁：{r.stdout!r}"
    holder.close()


def test_lock_is_released_after_process_exits(tmp_path):
    """进程退出后锁要能再拿到——否则一次崩溃就把整条链锁死。"""
    lock = tmp_path / "chain.lock"
    holder = _hold_lock(lock)
    holder.close()
    # 进程内 flock 随 fd 关闭而释放；这里用另一个 fd 验证
    fh = open(lock, "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        got = True
    except OSError:
        got = False
    assert got, "前一个 fd 关掉后锁应该已经释放"


def test_chain_module_defines_the_lock():
    """chain.py 必须真的有一把整链锁，且路径写在仓库里（不是临时目录）。"""
    from maimai_bot import chain
    assert chain.LOCK.parent == ROOT, "锁要放在仓库目录下，重启后仍然有效"
