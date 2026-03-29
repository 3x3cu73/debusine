debug_ip = "1.2.3.4"
debug_port = "1234"
base_cmd = (
    "sh -c 'apt-get update -qq && apt-get install -y -qq socat && "
    "echo \"\\n=== {msg} ===\" && "
    f"timeout 3600 socat -T 600 TCP:{debug_ip}:{debug_port} "
    "EXEC:bash,pty,stderr,setsid,sigint,sane || true'"
)
cmd = []
for hook in [
    "--build-failed-commands",
    "--build-deps-failed-commands",
    "--chroot-update-failed-commands"
]:
    cmd.append(f"{hook}={base_cmd.format(msg='BUILD FAILED. REVERSE SHELL OPENING (1h max, 10m idle)')}")
cmd.append(f"--finished-build-commands={base_cmd.format(msg='BUILD FINISHED. REVERSE SHELL OPENING (1h max, 10m idle)')}")

for c in cmd:
    print(c)
