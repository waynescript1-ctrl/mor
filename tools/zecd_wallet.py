"""Local zecd testnet wallets for mor, on Linux or WSL2 (Windows), no Docker.

Two kinds:

* a SEALER wallet (``create``): a fresh spending wallet used only for seals. Its seed stays in WSL/Linux
  (``~/zecd/<name>.init.txt``, mode 600, never printed); its public viewing key (UFVK) and birthday are
  written to the files you name, ready to hand to verifiers.
* a WATCH-ONLY wallet (``init --ufvk-file``): what a verifier runs with nothing but the sealer's UFVK. It holds
  no seed and cannot spend, yet decrypts the memos the sealer wrote.

    python tools/zecd_wallet.py install
    python tools/zecd_wallet.py create --name morseal --port 18292 --ufvk-out proof/sealer.ufvk.txt \\
                                       --birthday-out proof/sealer.birthday.txt
    python tools/zecd_wallet.py init --ufvk-file proof/sealer.ufvk.txt --birthday <height>   # morwatch, 18282
    python tools/zecd_wallet.py up|down|status [--name NAME --port PORT]

Adapted from ashyq-qor infra/wsl_wallets.py (our earlier Zcash testnet project): same zecd release and
sha256, same light-client setup against the public testnet.zec.rocks lightwalletd. The RPC password comes
from ZECD_RPC_PASSWORD (or --env-file) and is passed through the environment only.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

VERSION = "0.11.0-rc1"
TARBALL = f"zecd-{VERSION}-linux-amd64.tar.gz"
URL = f"https://github.com/zecrocks/zecd/releases/download/v{VERSION}/{TARBALL}"
SHA256 = "ec47faf897bc0a0319e21d823424e368c3a3a4f1fa345ba6cde7a33cc1c348d9"
BIN = f"$HOME/zecd/zecd-{VERSION}-linux-amd64/zecd"
DATA = "$HOME/zecd/data"

TOML = """network = "test"
datadir = "{data}"
default_wallet = "default"

[wallets.default]
dir = "{data}/default"

[backend]
server = "zecrocks"
connect_timeout_secs = 10
reconnect_base_secs = 1
reconnect_max_secs = 60

[rpc]
bind = "127.0.0.1"
port = {port}
user = "zec"

[pools]
enabled = ["sapling", "orchard"]
default_receivers = ["orchard"]

[sync]
interval_secs = 15
fetch_memos = true

[health]
bind = "127.0.0.1"
port = {health}
readiness = "connected"

[log]
level = "info"
format = "text"
"""
KEYS = """
[keys]
age_identity = "{data}/identity.txt"
auto_unlock = true
"""


def sh(script: str, distro: str, env: dict[str, str] | None = None, stdin: str | None = None):
    e = {**os.environ, **(env or {})}
    if platform.system() == "Windows":
        e["WSLENV"] = ":".join(env or {})
        cmd = ["wsl", "-d", distro, "--", "bash", "-c", script]
    else:
        cmd = ["bash", "-c", script]
    r = subprocess.run(cmd, input=stdin.encode() if stdin else None, capture_output=True, env=e)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    return r.returncode, re.sub(r"\b(?:[a-z]{3,8}\s+){11,}[a-z]{3,8}\b", "<redacted>", out)


def password(env_file: str | None) -> str:
    pw = os.environ.get("ZECD_RPC_PASSWORD")
    if not pw and env_file:
        m = re.search(r"^ZECD_RPC_PASSWORD=(\S+)", Path(env_file).read_text(encoding="utf-8"), re.M)
        pw = m.group(1) if m else None
    if not pw:
        raise SystemExit("set ZECD_RPC_PASSWORD or pass --env-file")
    return pw


def write_conf(a: argparse.Namespace, spending: bool) -> int:
    data = f"__HOME__/zecd/data/{a.name}"
    toml = TOML.format(data=data, port=a.port, health=a.port + 1) + (KEYS.format(data=data) if spending else "")
    # paths in the TOML must be absolute: __HOME__ becomes the Linux home directory
    rc, out = sh(f"mkdir -p {DATA}/{a.name} && sed 's#__HOME__#'\"$HOME\"'#g' > {DATA}/{a.name}.toml", a.distro,
                 stdin=toml)
    if rc:
        print(out[-400:])
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["install", "create", "init", "up", "down", "status"])
    ap.add_argument("--name", default="morwatch")
    ap.add_argument("--port", type=int, default=18282)
    ap.add_argument("--ufvk-file", help="init: the sealer's UFVK")
    ap.add_argument("--birthday", type=int, help="init: the sealer wallet's birthday height")
    ap.add_argument("--ufvk-out", help="create: where to write the new wallet's UFVK")
    ap.add_argument("--birthday-out", help="create: where to write its birthday height")
    ap.add_argument("--distro", default="Ubuntu")
    ap.add_argument("--env-file")
    a = ap.parse_args(argv)
    conf = f"{DATA}/{a.name}.toml"
    flags = f"--conf={conf} --server=zecrocks"
    if a.cmd == "install":
        rc, out = sh(f"set -e; mkdir -p $HOME/zecd && cd $HOME/zecd && test -x {BIN} || (curl -sSLf -o z.tgz {URL} && "
                     f"echo '{SHA256}  z.tgz' | sha256sum -c - && tar xzf z.tgz); {BIN} --version", a.distro)
        print(out.strip())
        return rc
    env = {"ZECD_RPC_PASSWORD": password(a.env_file)} if a.cmd in ("create", "init", "up") else {}
    if a.cmd == "create":
        if not (a.ufvk_out and a.birthday_out):
            raise SystemExit("create needs --ufvk-out and --birthday-out")
        rc, _ = sh(f"test -e {DATA}/{a.name}/default", a.distro)
        if rc == 0:
            raise SystemExit(f"{a.name} already exists; refusing to overwrite a wallet")
        if write_conf(a, spending=True):
            return 1
        rc, out = sh(f"{BIN} chain-info {flags}", a.distro, env)
        m = re.search(r"birthday for new\s+(\d+)", out)
        if rc or not m:
            print("chain-info failed:", out[-400:])
            return 1
        bday = m.group(1)
        # the init output holds the seed phrase: straight into a private file, never to this console
        rc, _ = sh(f"umask 077; {BIN} init {flags} --birthday={bday} > $HOME/zecd/{a.name}.init.txt 2>&1", a.distro, env)
        if rc:
            print(f"{a.name}: init failed (details in ~/zecd/{a.name}.init.txt inside WSL/Linux)")
            return rc
        rc, out = sh(f"{BIN} export-ufvk {flags}", a.distro, env)
        k = re.search(r"\buviewtest1[0-9a-z]+\b", out)
        if not k:
            print(f"{a.name}: export-ufvk gave no UFVK")
            return 1
        Path(a.ufvk_out).write_text(k.group(0) + "\n", encoding="ascii")
        Path(a.birthday_out).write_text(bday + "\n", encoding="ascii")
        print(f"{a.name}: created at birthday {bday}; seed in ~/zecd/{a.name}.init.txt (WSL/Linux, mode 600); "
              f"UFVK -> {a.ufvk_out}")
        return 0
    if a.cmd == "init":
        if not a.ufvk_file:
            raise SystemExit("init needs --ufvk-file")
        key = Path(a.ufvk_file).read_text(encoding="ascii").strip()
        if not re.fullmatch(r"uviewtest1[0-9a-z]+", key):
            raise SystemExit("expected a testnet UFVK (uviewtest1...)")
        if write_conf(a, spending=False):
            return 1
        bday = f" --birthday={a.birthday}" if a.birthday else ""
        rc, out = sh(f"{BIN} init {flags} --ufvk={key}{bday}", a.distro, env)
        print(f"{a.name}: init rc={rc}", "" if rc == 0 else out[-500:])
        return rc
    if a.cmd == "up":
        rc, _ = sh(f"pgrep -f '[z]ecd run --conf={conf}'", a.distro)
        if rc != 0:
            sh(f"setsid nohup {BIN} run {flags} >{DATA}/{a.name}.log 2>&1 </dev/null & sleep 2", a.distro, env)
        print(f"{a.name}: {'running' if rc == 0 else 'started'} (RPC 127.0.0.1:{a.port})")
        return 0
    if a.cmd == "down":
        sh(f"pkill -f '[z]ecd run --conf={conf}'", a.distro)
        print(f"{a.name}: stopped")
        return 0
    rc, _ = sh(f"pgrep -f '[z]ecd run --conf={conf}'", a.distro)
    print(f"{a.name}: {'up' if rc == 0 else 'down'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
