#!/bin/sh
# Rattle assumes Linux x86-64-v3. Treat missing kernel evidence as unknown.
set -eu
stop() {
    echo "Cannot verify Linux x86-64-v3. Use a supported machine or ask the administrator to expose v3 features and /proc/cpuinfo to this guest." >&2
    exit 1
}
[ "$(uname -sm)" = 'Linux x86_64' ] || stop
[ -r /proc/cpuinfo ] || stop
state=start
while :; do
    key=
    read -r key separator value || { [ -z "$key" ] || stop; break; }
    case "$key" in
        processor)
            [ "$state" != pending ] || stop
            state=pending ;;
        flags)
            [ "$state" = pending ] && [ "$separator" = : ] || stop
            for flag in lm cx16 lahf_lm popcnt pni ssse3 sse4_1 sse4_2 avx avx2 bmi1 bmi2 f16c fma abm movbe xsave; do
                case " $value " in
                    *" $flag "*) ;;
                    *) stop ;;
                esac
            done
            state=checked ;;
    esac
done < /proc/cpuinfo
[ "$state" = checked ] || stop
