"""Export a self-contained two-node HTTP health check and server defenses."""
import json
from pathlib import Path
import re
import shutil
from textwrap import indent

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "ddos-lab"


def export(out):
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    for name in ("auto_block.py", "cdn.py", "profiles.json", "check_blacklist.py",
                 "check_monitor.py", "pcap_features.py"):
        shutil.copyfile(LAB / name, out / name)
    (out / "cdn").mkdir(exist_ok=True)
    for name in ("nginx-edge.conf", "nginx-origin.conf"):
        shutil.copyfile(LAB / "cdn" / name, out / "cdn" / name)
    source = (LAB / "labctl.py").read_text(encoding="utf-8")
    a, b = source.index("PYTHON = "), source.index("NAMES = ")
    source = source[:a] + (
        "PYTHON = sys.executable\n"
        "HOSTS = {'client': '10.99.0.10', 'server': '10.99.0.30'}\n"
    ) + source[b:]
    source = re.sub(r"^ +background\('(udp-sink|reflector)'.*\n", "", source, flags=re.M)
    source = source.replace("；Mac 上使用 ./lab。", "。")
    assert "reflector" not in source and "d9-attack" not in source
    # The paired server check constructs two fresh, disconnected networks. The
    # control arm omits project rules from startup. It never removes a live rule.
    source = source.replace("def up():", "def up(*, protected=True):")
    start = source.index("        run(['nft', '-f', '-']", source.index('def up('))
    end = source.index("        (RUN / 'nginx.conf').write_text", start)
    source = source[:start] + "        if protected:\n" + indent(source[start:end], "    ") + source[end:]
    source = source.replace("        profile('medium', reload=False)", """        if protected:
            profile('medium', reload=False)
        else:
            (RUN / 'active-limit.conf').write_text('')
            (RUN / 'profile').write_text('control')""")
    start = source.index("        background('auto-block'")
    end = source.index("        background('nginx-launcher'", start)
    source = source[:start] + "        if protected:\n" + indent(source[start:end], "    ") + source[end:]
    (out / "labctl.py").write_text(source, encoding="utf-8")
    backend = (LAB / "services.py").read_text(encoding="utf-8")
    backend = '"""Loopback HTTP backend for the isolated health check."""\n' + backend[
        backend.index("import hashlib"):backend.index("def sink()")
    ].rstrip() + (
        "\n\n\nif __name__ == '__main__':\n"
        "    if sys.argv[1] == 'http':\n"
        "        http(sys.argv[2] if len(sys.argv) > 2 else '127.0.0.1',\n"
        "             int(sys.argv[3]) if len(sys.argv) > 3 else 8080)\n"
    )
    (out / "services.py").write_text(backend, encoding="utf-8")
    config = out / "config"
    config.mkdir(exist_ok=True)
    evidence = Path(__file__).resolve().parent / "evidence" / "blacklist"
    ipt = (evidence / "iptables-save.txt").read_text()
    ipt = re.sub(r"\[\d+:\d+\]", "[0:0]", ipt)
    ipt = "\n".join(row for row in ipt.splitlines() if not row.startswith("#")) + "\n"
    (config / "iptables.rules").write_text(ipt)
    nft = source[source.index("table inet d9 {"):]
    nft = nft[:nft.index("'''")]
    nft = re.sub(r"^    ", "", nft, flags=re.M)
    mid = json.loads((out / "profiles.json").read_text())["medium"]
    nft += (f"add rule inet d9 syn_limit limit rate over {mid['syn_pps']}/second "
            f"burst {mid['syn_burst']} packets counter name syn_dropped drop\n"
            f"add rule inet d9 udp_limit limit rate over {mid['udp_kbytes_s']} kbytes/second "
            f"burst {mid['udp_kbytes_s']} kbytes counter name udp_dropped drop\n")
    (config / "nftables.nft").write_text(nft)
    nginx = (evidence / "nginx-effective.txt").read_text()
    (config / "nginx.conf").write_text(re.sub(r"/tmp/[^\s;]+/base/run/", "", nginx))
    shutil.copyfile(evidence / "nginx-limit.txt", config / "active-limit.conf")


if __name__ == "__main__":
    import sys
    export(sys.argv[1])
