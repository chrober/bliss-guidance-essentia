/* Test-only Linux/AArch64 dynamic-loader interposer.
 * Simulate the CPU capability report without SHA2, not a different CPU.
 * Never install, link into the provider, or ship this file.
 */
#define _GNU_SOURCE
#include <asm/hwcap.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/auxv.h>
#include <unistd.h>

#if !defined(__aarch64__) || !defined(__linux__)
#error "ARM64 Linux test only"
#endif

unsigned long getauxval(unsigned long type)
{
    unsigned long (*next)(unsigned long) = dlsym(RTLD_NEXT, "getauxval");
    if (!next)
        _exit(121);
    unsigned long value = next(type);
    if (type == AT_HWCAP && (value & HWCAP_SHA2)) {
        const char *path = getenv("ESSENTIA_SHA_MASK_EVIDENCE");
        if (!path)
            _exit(122);
        int fd = open(path, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0600);
        if (fd < 0)
            _exit(123);
        char line[64];
        int n = snprintf(line, sizeof(line), "%ld\n", (long)getpid());
        if (n <= 0 || n >= (int)sizeof(line) || write(fd, line, (size_t)n) != n)
            _exit(124);
        close(fd);
        return value & ~((unsigned long)HWCAP_SHA2);
    }
    return value;
}
