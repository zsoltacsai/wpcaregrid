/* DISPOSABLE_TEST_ONLY -- VM guard witness for the pinned seccomp program.
 *
 * One syscall path per invocation; the parent forks the child, optionally
 * installs the pinned filter, execs this probe and decides the verdict from the
 * wait status. This program never reports its own kill: death by signal is only
 * observable by the parent, so a pinned kill action cannot be forged here.
 *
 * Modes:
 *   netlink  socket(AF_NETLINK, SOCK_RAW, 0)   pinned filter: EPERM, not killed
 *   unix     socket(AF_UNIX, SOCK_STREAM, 0)   pinned filter: allowed
 *   i386     socket via `int $0x80`            pinned filter: SIGSYS (AUDIT_ARCH_I386)
 *   x32      socket with the x32 syscall bit   pinned filter: SIGSYS (nr >= 0x40000000)
 *
 * Exit 0 when the syscall completed, 3 when it failed with errno; anything else
 * is a probe failure. Build: cc -O2 -Wall -Wextra -Werror -static.
 */
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <unistd.h>

#ifndef __NR_socket
#error "__NR_socket is required"
#endif

#define X32_SYSCALL_BIT 0x40000000UL
#define I386_NR_socket 359
#define AF_NETLINK_VALUE 16

static int report(long fd_or_error, int failed)
{
    if (fd_or_error >= 0) {
        close((int)fd_or_error);
        printf("RESULT=ok\n");
        return 0;
    }
    printf("ERRNO=%ld\n", -fd_or_error);
    return failed;
}

static long int80(long nr, long a1, long a2, long a3)
{
    long ret;
    __asm__ volatile("int $0x80"
                     : "=a"(ret)
                     : "0"(nr), "b"(a1), "c"(a2), "d"(a3)
                     : "memory");
    return ret;
}

int main(int argc, char **argv)
{
    if (argc != 2) {
        fprintf(stderr, "usage: %s netlink|unix|i386|x32\n", argv[0]);
        return 2;
    }
    if (!strcmp(argv[1], "netlink")) {
        int fd = socket(AF_NETLINK_VALUE, SOCK_RAW, 0);
        return report(fd < 0 ? -errno : fd, 3);
    }
    if (!strcmp(argv[1], "unix")) {
        int fd = socket(AF_UNIX, SOCK_STREAM, 0);
        return report(fd < 0 ? -errno : fd, 3);
    }
    if (!strcmp(argv[1], "i386")) {
        long ret = int80(I386_NR_socket, AF_NETLINK_VALUE, SOCK_RAW, 0);
        return report(ret, 3);
    }
    if (!strcmp(argv[1], "x32")) {
        long ret = syscall((long)(X32_SYSCALL_BIT | (unsigned long)__NR_socket),
                           AF_NETLINK_VALUE, SOCK_RAW, 0);
        return report(ret, 3);
    }
    fprintf(stderr, "unknown mode: %s\n", argv[1]);
    return 2;
}
