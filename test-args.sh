CMD="sh -c 'if [ \"\$1\" = \"%S\"\"BUILD_CHROOT_EXEC\" ]; then shift; fi; \"\$@\" sh -c \"echo Hello\"' _ %SBUILD_CHROOT_EXEC"
echo "Unsubstituted:"
eval "$CMD"

CMD2="sh -c 'if [ \"\$1\" = \"%S\"\"BUILD_CHROOT_EXEC\" ]; then shift; fi; \"\$@\" sh -c \"echo Hello\"' _ schroot -c my-chroot --"
echo "Substituted:"
eval "$CMD2"
