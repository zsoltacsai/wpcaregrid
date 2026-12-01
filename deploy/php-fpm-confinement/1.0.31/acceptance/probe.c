/* Static, no-content open/close probe. Its supervisor attests label, namespace,
 * executable inode, UID/groups/capabilities and descriptor set BEFORE GO.
 * No host pathname is ever executed by this probe. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/capability.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

static long long now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_REALTIME, &t)) _exit(70);
    return (long long)t.tv_sec * 1000000000LL + t.tv_nsec;
}
int main(int argc, char **argv) {
    if (argc != 3 || argv[1][0] != '/') return 64;
    int flags;
    if (!strcmp(argv[2], "r")) flags = O_RDONLY;
    else if (!strcmp(argv[2], "w")) flags = O_WRONLY;
    else if (!strcmp(argv[2], "rw")) flags = O_RDWR;
    else return 64; /* exec needs a separate reviewed producer */
    struct __user_cap_header_struct h = {_LINUX_CAPABILITY_VERSION_3, 0};
    struct __user_cap_data_struct d[2] = {{0}};
    if (syscall(SYS_capget, &h, d) || d[0].effective || d[1].effective ||
        d[0].permitted || d[1].permitted || d[0].inheritable || d[1].inheritable)
        return 77;
    if (getuid() != geteuid() || getgid() != getegid()) return 77;
    printf("{\"ready\":true,\"pid\":%ld,\"uid\":%ld,\"gid\":%ld}\n",
           (long)getpid(), (long)getuid(), (long)getgid());
    fflush(stdout);
    char go;
    if (read(STDIN_FILENO, &go, 1) != 1 || go != 'G') return 77;
    long long t0 = now();
    int fd = open(argv[1], flags | O_NONBLOCK | O_CLOEXEC);
    int error = fd < 0 ? errno : 0;
    if (fd >= 0 && close(fd)) return 74;
    long long t1 = now();
    printf("{\"pid\":%ld,\"errno\":%d,\"t0\":%lld,\"t1\":%lld}\n",
           (long)getpid(), error, t0, t1);
    return 0;
}
