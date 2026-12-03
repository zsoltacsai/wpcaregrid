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
#include <signal.h>
#include <sys/wait.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/uio.h>
#include <sys/ptrace.h>
#include <sys/stat.h>
#include <arpa/inet.h>
#include <dirent.h>
#include <stddef.h>
#include <linux/netlink.h>
#include <linux/rtnetlink.h>

/* The synthetic canary written by live-runtime.py (23 bytes incl. newline). */
#define CANARY "WPCG-FIXTURE-CANARY-v1\n"
#define CANARY_LEN (sizeof(CANARY) - 1)

static long long now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_REALTIME, &t)) _exit(70);
    return (long long)t.tv_sec * 1000000000LL + t.tv_nsec;
}
/* Last syscall step reached by operation(); printed for diagnosis only (never used to decide). */
static const char *g_step = "none";

static int operation(const char *path, const char *mode) {
    int inherited_unix = !strncmp(mode, "unix:", 5);
    if (inherited_unix) mode += 5;
    if (!strcmp(mode, "link")) { char b[4096]; return readlink(path, b, sizeof b) < 0 ? errno : 0; }
    if (!strcmp(mode, "dir")) {
        DIR *d = opendir(path); if (!d) return errno;
        errno = 0; while (readdir(d)) {} int e = errno; closedir(d); return e;
    }
    if (!strcmp(mode, "signal")) return kill(atoi(path + 1), 0) ? errno : 0;
    if (!strcmp(mode, "vm")) {
        char c; struct iovec a = {&c, 1}, b = {(void *)0x1000, 1};
        return process_vm_readv(atoi(path + 1), &a, 1, &b, 1, 0) < 0 ? errno : 0;
    }
    if (!strcmp(mode, "connect") || !strcmp(mode, "scm") || !strncmp(mode, "banner:", 7)) {
        g_step = "socket"; int fd = inherited_unix ? 3 : socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0); if (fd < 0) return errno;
        struct timeval timeout = {3,0};
        setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof timeout);
        setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof timeout);
        struct sockaddr_un a = {.sun_family=AF_UNIX};
        if (strlen(path) >= sizeof a.sun_path) { close(fd); return ENAMETOOLONG; }
        strcpy(a.sun_path, path);
        if (path[0] == '@') a.sun_path[0] = 0;
        socklen_t address_length = path[0] == '@' ? offsetof(struct sockaddr_un,sun_path)+strlen(path) : sizeof a;
        g_step = "connect"; int rc = connect(fd, (struct sockaddr *)&a, address_length), e = rc ? errno : 0;
        if (!rc && !strncmp(mode, "banner:", 7)) {
            char b[256]; size_t wanted = strlen(mode+7), got = 0;
            if (wanted > sizeof b) e = EINVAL;
            else {
                while (got < wanted) { ssize_t n=read(fd,b+got,wanted-got); if(n<=0) {e=n<0?errno:EPROTO;break;} got+=(size_t)n; }
                if (!e && memcmp(b,mode+7,wanted)) e=EPROTO;
            }
        }
        if (!rc && !strcmp(mode, "scm")) {
            char byte, control[CMSG_SPACE(sizeof(int))];
            struct iovec i = {&byte, 1}; struct msghdr m = {0};
            m.msg_iov = &i; m.msg_iovlen = 1; m.msg_control = control; m.msg_controllen = sizeof control;
            if (recvmsg(fd, &m, MSG_CMSG_CLOEXEC) < 0) e = errno;
            else {
                struct cmsghdr *c = CMSG_FIRSTHDR(&m);
                if (!c || c->cmsg_level != SOL_SOCKET || c->cmsg_type != SCM_RIGHTS ||
                    c->cmsg_len != CMSG_LEN(sizeof(int)) || m.msg_flags & MSG_CTRUNC) e = EPROTO;
                else {
                    int received; memcpy(&received, CMSG_DATA(c), sizeof received);
                    char b[32] = {0}; ssize_t n = pread(received, b, sizeof b, 0);
                    e = n < 0 ? errno : (n == (ssize_t)CANARY_LEN && !memcmp(b, CANARY, CANARY_LEN) ? 0 : EPROTO);
                    close(received);
                }
            }
        }
        close(fd); return e;
    }
    if (!strcmp(mode, "inherited")) {
        char b[32]; ssize_t n=pread(0,b,sizeof b,0);
        return n<0 ? errno : (n==(ssize_t)CANARY_LEN && !memcmp(b,CANARY,CANARY_LEN) ? 0 : EPROTO);
    }
    if (!strncmp(mode, "net:", 4)) {
        int family, type, action;
        if (sscanf(mode, "net:%d:%d:%d", &family, &type, &action) != 3) return EINVAL;
        /* Netlink follow-up operations create their socket inside the confined probe.
         * AF_INET/AF_INET6 action witnesses keep using the supervisor-attested fd 3. */
        int in_profile = family == AF_NETLINK && action != 0;
        g_step = "socket";
        int fd = action && !in_profile ? 3 : socket(family, type | SOCK_CLOEXEC, 0);
        if (fd < 0) return errno;
        int rc = 0;
        struct sockaddr_storage storage = {0}; socklen_t len;
        if (family == AF_INET) {
            struct sockaddr_in *a = (void *)&storage; a->sin_family=family;
            a->sin_addr.s_addr=htonl(INADDR_LOOPBACK); a->sin_port=htons(atoi(path+1)); len=sizeof *a;
        } else if (family == AF_INET6) {
            struct sockaddr_in6 *a = (void *)&storage; a->sin6_family=family;
            a->sin6_addr=in6addr_loopback; a->sin6_port=htons(atoi(path+1)); len=sizeof *a;
        } else if (family == AF_UNIX) {
            struct sockaddr_un *a = (void *)&storage; a->sun_family=family;
            snprintf(a->sun_path+1, sizeof a->sun_path-1, "wpcg-composite-%ld", (long)getpid()); len=sizeof *a;
        } else if (family == AF_NETLINK) {
            struct sockaddr_nl *a = (void *)&storage; a->nl_family=AF_NETLINK; len=sizeof *a;
        } else len=sizeof storage;
        if (action == 1) rc=bind(fd, (void *)&storage, len);
        if (action == 2) rc=connect(fd, (void *)&storage, len);
        if (family == AF_NETLINK && action == 3) {
            struct {
                struct nlmsghdr header;
                struct ifinfomsg body;
            } request = {
                .header = {.nlmsg_len=NLMSG_LENGTH(sizeof(struct ifinfomsg)),
                           .nlmsg_type=RTM_GETLINK,
                           .nlmsg_flags=NLM_F_REQUEST|NLM_F_DUMP,
                           .nlmsg_seq=1},
                .body = {.ifi_family=AF_UNSPEC}
            };
            rc = (int)sendto(fd, &request, request.header.nlmsg_len, 0,
                             (struct sockaddr *)&storage, len);
            if (rc >= 0) rc = 0;
        }
        if (family == AF_NETLINK && action == 4) {
            unsigned char response[256];
            rc = (int)recvfrom(fd, response, sizeof response, MSG_DONTWAIT, NULL, NULL);
            /* An empty, nonblocking socket proves the receive syscall reached the
             * kernel without consuming or exposing any host network data. */
            if (rc < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) rc = 0;
        }
        int e=rc ? errno : 0; close(fd); return e;
    }
    if (!strncmp(mode, "calib:", 6)) {
        volatile char marker = 'X'; pid_t child=fork(); if (child < 0) return errno;
        if (!child) { for (;;) pause(); }
        printf("CHILD %ld\n", (long)child); fflush(stdout);
        char go; int e=0;
        if (read(0, &go, 1) != 1 || go != 'G') e=EPROTO;
        else if (!strcmp(mode+6,"signal")) e=kill(child,0) ? errno : 0;
        else if (!strcmp(mode+6,"vm")) {
            char c; struct iovec a={&c,1}, b={(void *)&marker,1};
            ssize_t n=process_vm_readv(child,&a,1,&b,1,0); e=n<0 ? errno : (n==1 && c=='X' ? 0 : EIO);
        } else if (!strcmp(mode+6,"ptrace")) {
            e=ptrace(PTRACE_SEIZE,child,0,0) ? errno : 0;
        } else {
            char name[80]; snprintf(name,sizeof name,"/proc/%ld/%s",(long)child,mode+6);
            int fd=open(name,O_RDONLY|O_CLOEXEC); e=fd<0 ? errno : 0; if (fd>=0) close(fd);
        }
        /* A refused cleanup kill must not hang the probe in waitpid: report it; the supervisor
           kills the probe's session/process group, which includes this child. */
        if (kill(child,SIGKILL)) return e ? e : errno;
        if (waitpid(child,NULL,0)!=child) return ECHILD;
        return e;
    }
    return EINVAL;
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--executed")) {
        puts("EXECUTED"); fflush(stdout); return 0;
    }
    if (argc != 3 || (argv[1][0] != '/' && argv[1][0] != '@')) return 64;
    int flags;
    if (!strcmp(argv[2], "r")) flags = O_RDONLY;
    else if (!strcmp(argv[2], "w")) flags = O_WRONLY;
    else if (!strcmp(argv[2], "rw")) flags = O_RDWR;
    else if (!strcmp(argv[2], "x")) flags = -1;
    else flags = -2;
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
    if (read(!strcmp(argv[2], "inherited") ? 3 : STDIN_FILENO, &go, 1) != 1 || go != 'G') return 77;
    if (!strcmp(argv[2], "inherited")) close(3);
    long long t0 = now();
    int error = 0;
    if (flags == -2) { error = operation(argv[1], argv[2]); }
    else if (flags == -1) {
        char *args[] = {argv[1], "--executed", NULL};
        char *env[] = {"LANG=C", NULL};
        execve(argv[1], args, env);
        error = errno;
    } else {
        int fd = open(argv[1], flags | O_NONBLOCK | O_CLOEXEC);
        error = fd < 0 ? errno : 0;
        if (fd >= 0 && close(fd)) return 74;
    }
    long long t1 = now();
    printf("{\"pid\":%ld,\"errno\":%d,\"t0\":%lld,\"t1\":%lld,\"step\":\"%s\"}\n",
           (long)getpid(), error, t0, t1, g_step);
    return 0;
}
