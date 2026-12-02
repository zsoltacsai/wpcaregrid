/*
 * wpcaregrid-php-fpm-confinement 1.0.31 -- pinned x86_64 seccomp filter.
 *
 * Claim: the task that loads this classic-BPF filter can never create an
 * AF_NETLINK socket. socket(2) is the only syscall that creates one, and it is
 * refused with EPERM before any LSM hook runs. Nothing else is restricted.
 *
 * Why this exists: on the pinned Ubuntu 26.04 / kernel 7.0.0 / AppArmor 5 stack
 * the kernel does not mediate AF_NETLINK socket creation with AppArmor network
 * rules. Measured (PR #500 diagnostics): AF_NETLINK/SOCK_RAW creation succeeds
 * under every candidate `network netlink` form, and bind/connect/send/receive
 * on a socket created outside the profile are not mediated either. The former
 * "allow create, deny post-create" AppArmor amendment was withdrawn; seccomp is
 * the enforcement boundary for socket creation, and AppArmor keeps its audited
 * file/unix/inet denials.
 *
 * ABI guards (both mandatory, both fail closed):
 *   - `arch` must be exactly AUDIT_ARCH_X86_64. Any other audit architecture
 *     (notably AUDIT_ARCH_I386 via the int 0x80 entry path) is killed, so a
 *     32-bit compatibility entry cannot reach an unguarded syscall table.
 *   - a syscall number with the x32 bit (0x40000000) set is killed. x32 shares
 *     AUDIT_ARCH_X86_64 but indexes a different table, so the arch test alone
 *     would miss `__X32_SYSCALL_BIT + __NR_socket`.
 *
 * Filter layout (11 instructions, 88 bytes):
 *   0  load seccomp_data.arch
 *   1  == AUDIT_ARCH_X86_64 ? 3 : 2
 *   2  return KILL_PROCESS                        (foreign ABI)
 *   3  load seccomp_data.nr
 *   4  >= 0x40000000 ? 5 : 6
 *   5  return KILL_PROCESS                        (x32 ABI)
 *   6  == __NR_socket ? 7 : 10
 *   7  load seccomp_data.args[0] (low 32 bits; AF_* values are small)
 *   8  == AF_NETLINK ? 9 : 10
 *   9  return ERRNO | EPERM
 *  10  return ALLOW
 *
 * The byte stream written by --emit is the exact `struct sock_filter[]` image
 * that `setpriv --seccomp-filter` expects and that `prctl(PR_SET_SECCOMP,
 * SECCOMP_MODE_FILTER, ...)` consumes. `seccomp/netlink-deny-x86_64.bpf` is the
 * committed, SHA256-pinned copy; the offline suite compiles this file and
 * requires byte equality, and the live collector compares the loaded kernel
 * filter against the pinned bytes.
 *
 * Build/emit: cc -O2 -Wall -Wextra -Werror netlink-deny-x86_64.c -o /tmp/f
 *             /tmp/f seccomp/netlink-deny-x86_64.bpf
 */
#include <errno.h>
#include <stddef.h>
#include <stdio.h>

#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sys/socket.h>
#include <sys/syscall.h>

#ifndef __NR_socket
#error "__NR_socket is required for the pinned x86_64 ABI"
#endif

#define X32_SYSCALL_BIT 0x40000000u

static const struct sock_filter program[] = {
    BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
    BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_X86_64, 1, 0),
    BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
    BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
    BPF_JUMP(BPF_JMP | BPF_JGE | BPF_K, X32_SYSCALL_BIT, 0, 1),
    BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
    BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_socket, 0, 3),
    BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, args[0])),
    BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AF_NETLINK, 0, 1),
    BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EPERM),
    BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
};

/* The raw on-disk form is fixed by the kernel ABI. */
_Static_assert(sizeof(struct sock_filter) == 8, "sock_filter ABI drift");
_Static_assert(sizeof(program) / sizeof(program[0]) == 11, "instruction count drift");
_Static_assert(AUDIT_ARCH_X86_64 == 0xc000003e, "x86_64 audit arch drift");
_Static_assert(AF_NETLINK == 16, "AF_NETLINK drift");
_Static_assert(SECCOMP_RET_KILL_PROCESS == 0x80000000u, "kill action drift");
_Static_assert((SECCOMP_RET_ERRNO | EPERM) == 0x00050001u, "errno action drift");

int main(int argc, char **argv)
{
    FILE *out;

    if (argc != 2) {
        fprintf(stderr, "usage: %s OUTPUT.bpf\n", argv[0]);
        return 2;
    }
    out = fopen(argv[1], "wb");
    if (out == NULL) {
        perror("fopen");
        return 1;
    }
    if (fwrite(program, sizeof program, 1, out) != 1 || fclose(out) != 0) {
        perror("write");
        return 1;
    }
    return 0;
}
