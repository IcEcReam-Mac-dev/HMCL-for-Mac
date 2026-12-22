/*
 * HMCL 原生启动器（替代原来的 bash 脚本）
 * 路径：/Applications/HMCL.app/Contents/MacOS/HMCL
 *
 * 为什么要用原生可执行文件而不是 shell 脚本：
 *   MetalFrame（LSFG 插帧）通过 DYLD_INSERT_LIBRARIES 注入 liblsfg_metal.dylib。
 *   /bin/bash 是 SIP 保护的系统二进制，macOS 在 exec 它时会清空所有 DYLD_* 变量，
 *   导致注入无法传到 HMCL 以及 HMCL 派生的游戏进程。
 *   本文件是自研 Mach-O（非系统二进制、未启用 hardened runtime），
 *   exec 时完整保留环境变量，注入即可一路传到游戏进程。
 *
 * 行为与原脚本保持一致：
 *   - 数据全部在 Contents/Resources/data（.hmcl / hmcl-user / .minecraft）
 *   - 工作目录 = data（游戏目录在配置里是相对路径 .minecraft）
 *   - 优先 Java 21（与内置 JavaFX 21 匹配），其次 17 / 25 / 27
 *   - 单实例保护（flock），HMCL_ALLOW_MULTI=1 可绕过
 *   - 日志写入 <data>/.hmcl/logs/launcher.log，>1MB 轮转
 *
 * 环境变量：HMCL_JAVA_HOME / HMCL_DATA_DIR / HMCL_ALLOW_MULTI
 * 诊断：--launcher-check（打印环境后退出）
 *       --env-probe（用 java -version 验证 DYLD 注入是否抵达 java，随后退出）
 *
 * 编译时定义 MACOS_NATIVE_TITLEBAR 时，表示 HMCL.jar 已打过 macOS 原生标题栏
 * 补丁，此时自动追加 -Dhmcl.self_integrity_check.disable=true 以跳过本体校验。
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <time.h>
#include <signal.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <sys/file.h>
#include <sys/utsname.h>
#include <mach-o/dyld.h>

#define MAX_ARGS 128

static char g_contents[PATH_MAX];
static char g_res[PATH_MAX];
static char g_data_root[PATH_MAX];
static char g_data_dir[PATH_MAX];
static char g_user_dir[PATH_MAX];
static char g_log_dir[PATH_MAX];
static char g_log_file[PATH_MAX];
static char g_jar[PATH_MAX];
static char g_icon[PATH_MAX];
static char g_fx_dir[PATH_MAX];

static pid_t g_child = -1;

/* ---------------- 基础工具 ---------------- */

static void logf(const char *fmt, ...) {
    if (g_log_file[0] == '\0') return;
    FILE *f = fopen(g_log_file, "a");
    if (!f) return;
    time_t t = time(NULL);
    struct tm tmv;
    localtime_r(&t, &tmv);
    char ts[32];
    strftime(ts, sizeof ts, "%Y-%m-%d %H:%M:%S", &tmv);
    fprintf(f, "[%s] ", ts);
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

static int is_dir(const char *p) {
    struct stat st;
    return p && stat(p, &st) == 0 && S_ISDIR(st.st_mode);
}

static int is_exec(const char *p) {
    struct stat st;
    return p && stat(p, &st) == 0 && S_ISREG(st.st_mode) && access(p, X_OK) == 0;
}

static void join2(char *out, size_t n, const char *a, const char *b) {
    snprintf(out, n, "%s/%s", a, b);
}

/* 弹出 macOS 原生提示框 */
static void alert_msg(const char *title, const char *msg) {
    char script[2048];
    snprintf(script, sizeof script, "display alert \"%s\" message \"%s\"", title, msg);
    pid_t pid = fork();
    if (pid == 0) {
        execl("/usr/bin/osascript", "osascript", "-e", script, (char *)NULL);
        _exit(127);
    }
    if (pid > 0) {
        int st;
        waitpid(pid, &st, 0);
    }
}

/* 执行外部命令并等待；envp 为 NULL 时继承当前环境 */
static int spawn_wait(char *const argv[], char *const envp[]) {
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (pid == 0) {
        if (envp) execve(argv[0], argv, envp);
        else execv(argv[0], argv);
        _exit(127);
    }
    int st = 0;
    if (waitpid(pid, &st, 0) < 0) return -1;
    return WIFEXITED(st) ? WEXITSTATUS(st) : -1;
}

/* 执行外部命令并捕获输出（stderr 合并到 stdout） */
static int spawn_capture(char *const argv[], char *const envp[], char *out, size_t n) {
    int fds[2];
    if (pipe(fds) != 0) return -1;
    pid_t pid = fork();
    if (pid < 0) { close(fds[0]); close(fds[1]); return -1; }
    if (pid == 0) {
        close(fds[0]);
        dup2(fds[1], STDOUT_FILENO);
        dup2(fds[1], STDERR_FILENO);
        close(fds[1]);
        if (envp) execve(argv[0], argv, envp);
        else execv(argv[0], argv);
        _exit(127);
    }
    close(fds[1]);
    size_t used = 0;
    ssize_t r;
    while (used + 1 < n && (r = read(fds[0], out + used, n - 1 - used)) > 0) used += (size_t)r;
    out[used] = '\0';
    close(fds[0]);
    int st = 0;
    waitpid(pid, &st, 0);
    return WIFEXITED(st) ? WEXITSTATUS(st) : -1;
}

/* ---------------- 路径解析 ---------------- */

static void resolve_paths(void) {
    char exe[PATH_MAX];
    uint32_t sz = sizeof exe;
    if (_NSGetExecutablePath(exe, &sz) != 0) {
        snprintf(exe, sizeof exe, "%s", ".");
    }
    char real[PATH_MAX];
    if (!realpath(exe, real)) snprintf(real, sizeof real, "%s", exe);

    /* real = .../Contents/MacOS/HMCL → 去掉两级得到 Contents */
    char tmp[PATH_MAX];
    snprintf(tmp, sizeof tmp, "%s", real);
    char *s = strrchr(tmp, '/');
    if (s) *s = '\0';            /* .../Contents/MacOS */
    s = strrchr(tmp, '/');
    if (s) *s = '\0';            /* .../Contents */
    snprintf(g_contents, sizeof g_contents, "%s", tmp);

    join2(g_res, sizeof g_res, g_contents, "Resources");
    join2(g_jar, sizeof g_jar, g_res, "HMCL.jar");
    join2(g_icon, sizeof g_icon, g_res, "hmcl.png");
    join2(g_fx_dir, sizeof g_fx_dir, g_res, "javafx");
    join2(g_data_root, sizeof g_data_root, g_res, "data");
    join2(g_user_dir, sizeof g_user_dir, g_data_root, "hmcl-user");

    const char *override = getenv("HMCL_DATA_DIR");
    if (override && *override) snprintf(g_data_dir, sizeof g_data_dir, "%s", override);
    else join2(g_data_dir, sizeof g_data_dir, g_data_root, ".hmcl");

    join2(g_log_dir, sizeof g_log_dir, g_data_dir, "logs");
    join2(g_log_file, sizeof g_log_file, g_log_dir, "launcher.log");
}

/* ---------------- Java 选择 ---------------- */

static int try_java_home(const char *home, char *out, size_t n) {
    if (!home || !*home) return 0;
    char p[PATH_MAX];
    join2(p, sizeof p, home, "bin/java");
    if (!is_exec(p)) return 0;
    snprintf(out, n, "%s", p);
    return 1;
}

static int pick_java(char *out, size_t n) {
    if (try_java_home(getenv("HMCL_JAVA_HOME"), out, n)) return 1;

    static const char *cands[] = {
        "/Library/Java/JavaVirtualMachines/zulu-21.jdk/Contents/Home",
        "/Library/Java/JavaVirtualMachines/zulu-17.jdk/Contents/Home",
        "/Library/Java/JavaVirtualMachines/zulu-25.jre/Contents/Home",
        "/Library/Java/JavaVirtualMachines/zulu-27.jdk/Contents/Home",
        NULL
    };
    for (int i = 0; cands[i]; i++) {
        if (try_java_home(cands[i], out, n)) return 1;
    }

    /* 退回 /usr/libexec/java_home（用干净环境，避免把插帧库注进探测进程） */
    char *jh_argv[] = { "/usr/libexec/java_home", NULL };
    char *jh_env[] = { "PATH=/usr/bin:/bin", NULL };
    char buf[PATH_MAX];
    if (spawn_capture(jh_argv, jh_env, buf, sizeof buf) == 0) {
        char *nl = strpbrk(buf, "\r\n");
        if (nl) *nl = '\0';
        if (try_java_home(buf, out, n)) return 1;
    }

    if (is_exec("/usr/bin/java")) { snprintf(out, n, "%s", "/usr/bin/java"); return 1; }
    return 0;
}

/* 读取 java 主版本号；探测时使用最小环境，避免注入库影响探测进程 */
static int java_major(const char *javabin) {
    char arg[PATH_MAX + 16];
    snprintf(arg, sizeof arg, "%s", javabin);
    char *argv[] = { arg, "-version", NULL };
    const char *home = getenv("HOME");
    char homeenv[PATH_MAX + 8];
    snprintf(homeenv, sizeof homeenv, "HOME=%s", home ? home : "/");
    char *envp[] = { "PATH=/usr/bin:/bin", homeenv, NULL };

    char buf[1024];
    if (spawn_capture(argv, envp, buf, sizeof buf) != 0) return 0;

    const char *p = strstr(buf, "version \"");
    if (!p) return 0;
    p += 9;
    if (p[0] == '1' && p[1] == '.') p += 2;
    return atoi(p);
}

/* ---------------- 信号转发 ---------------- */

static void on_signal(int sig) {
    if (g_child > 0) kill(g_child, sig);
}

/* ---------------- 主流程 ---------------- */

int main(int argc, char *argv[]) {
    resolve_paths();

    mkdir(g_data_dir, 0755);
    mkdir(g_log_dir, 0755);

    /* 日志轮转：>1MB 压成 .1 */
    struct stat lst;
    if (stat(g_log_file, &lst) == 0 && lst.st_size > 1048576) {
        char rot[PATH_MAX + 4];
        snprintf(rot, sizeof rot, "%s.1", g_log_file);
        rename(g_log_file, rot);
    }

    char java[PATH_MAX] = {0};
    int have_java = pick_java(java, sizeof java);
    int major = have_java ? java_major(java) : 0;

    /* ---- 诊断模式 ---- */
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--launcher-check") == 0) {
            printf("EXE      : %s\n", g_contents);
            printf("JAVA_BIN : %s\n", have_java ? java : "<未找到>");
            printf("JAVA_VER : major=%d\n", major);
            printf("JAR      : %s\n", g_jar);
            printf("DATA_DIR : %s\n", g_data_dir);
            printf("USER_DIR : %s\n", g_user_dir);
            printf("LOG_FILE : %s\n", g_log_file);
            const char *d = getenv("DYLD_INSERT_LIBRARIES");
            printf("DYLD_INSERT_LIBRARIES : %s\n", d ? d : "<未设置>");
            return 0;
        }
    }

    /* ---- 环境探针：验证注入是否能抵达 java ---- */
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--env-probe") == 0) {
            if (!have_java) { fprintf(stderr, "no java\n"); return 1; }
            char *pargv[] = { java, "-version", NULL };
            execv(java, pargv);   /* 完整继承环境，验证注入链路 */
            perror("execv");
            return 1;
        }
    }

    /* ---- 前置检查 ---- */
    if (!have_java) {
        alert_msg("未找到 Java",
                  "HMCL 需要 Java 17 或更高版本。请安装 JDK，或用环境变量 HMCL_JAVA_HOME 指定 JDK 路径。");
        return 1;
    }
    if (access(g_jar, R_OK) != 0) {
        alert_msg("找不到启动器文件", "Contents/Resources/HMCL.jar 不存在。");
        return 1;
    }
    if (access(g_data_dir, W_OK) != 0) {
        alert_msg("无法写入数据目录",
                  "HMCL 需要读写 Contents/Resources/data/.hmcl，请检查 /Applications/HMCL.app 的权限。");
        return 1;
    }

    /* ---- 单实例保护：flock 锁文件（父进程持有，子进程关闭） ---- */
    char lockpath[PATH_MAX];
    join2(lockpath, sizeof lockpath, g_data_dir, "launcher.lock");
    int lockfd = -1;
    const char *multi = getenv("HMCL_ALLOW_MULTI");
    if (!(multi && strcmp(multi, "1") == 0)) {
        lockfd = open(lockpath, O_RDWR | O_CREAT, 0644);
        if (lockfd >= 0 && flock(lockfd, LOCK_EX | LOCK_NB) != 0) {
            logf("检测到已在运行的 HMCL，本次启动取消");
            alert_msg("HMCL 已在运行",
                      "已经有一个 HMCL 实例在运行。确实需要多开可设置环境变量 HMCL_ALLOW_MULTI=1。");
            return 0;
        }
    }

    /* ---- 组装 java 参数 ---- */
    char *args[MAX_ARGS];
    int k = 0;
    static char a_hmcl_dir[PATH_MAX + 32], a_hmcl_home[PATH_MAX + 32];
    static char a_icon[PATH_MAX + 32], a_modpath[PATH_MAX * 3];

    args[k++] = java;
    snprintf(a_hmcl_dir, sizeof a_hmcl_dir, "-Dhmcl.dir=%s", g_data_dir);
    args[k++] = a_hmcl_dir;
    snprintf(a_hmcl_home, sizeof a_hmcl_home, "-Dhmcl.home=%s", g_user_dir);
    args[k++] = a_hmcl_home;
    args[k++] = "-Dfile.encoding=UTF-8";
    args[k++] = "-Djdk.attach.allowAttachSelf=true";
#ifdef MACOS_NATIVE_TITLEBAR
    args[k++] = "-Dhmcl.self_integrity_check.disable=true";
#endif
    args[k++] = "-Xdock:name=HMCL";
    snprintf(a_icon, sizeof a_icon, "-Xdock:icon=%s", g_icon);
    args[k++] = a_icon;

    /* 内置 JavaFX：Java 21 + Apple Silicon 时走 --module-path，跳过 HMCL 自补丁 */
    int fx_enabled = 0;
    if (major == 21) {
        struct utsname un;
        if (uname(&un) == 0 && strcmp(un.machine, "arm64") == 0) {
            char base[PATH_MAX], gfx[PATH_MAX], ctl[PATH_MAX];
            join2(base, sizeof base, g_fx_dir, "javafx-base-21.0.8-mac-aarch64.jar");
            join2(gfx, sizeof gfx, g_fx_dir, "javafx-graphics-21.0.8-mac-aarch64.jar");
            join2(ctl, sizeof ctl, g_fx_dir, "javafx-controls-21.0.8-mac-aarch64.jar");
            if (access(base, R_OK) == 0 && access(gfx, R_OK) == 0 && access(ctl, R_OK) == 0) {
                snprintf(a_modpath, sizeof a_modpath, "--module-path=%s:%s:%s", base, gfx, ctl);
                args[k++] = a_modpath;
                args[k++] = "--add-modules=javafx.base,javafx.graphics,javafx.controls";
                fx_enabled = 1;
            }
        }
    }

    args[k++] = "-jar";
    args[k++] = g_jar;
    for (int i = 1; i < argc && k < MAX_ARGS - 1; i++) args[k++] = argv[i];
    args[k] = NULL;

    /* ---- 工作目录：游戏目录配置为相对路径 .minecraft，按 cwd 解析 ---- */
    char work[PATH_MAX];
    char mc[PATH_MAX];
    join2(mc, sizeof mc, g_data_root, ".minecraft");
    if (is_dir(mc)) {
        snprintf(work, sizeof work, "%s", g_data_root);
    } else {
        char parent[PATH_MAX];
        snprintf(parent, sizeof parent, "%s", g_data_dir);
        char *s = strrchr(parent, '/');
        if (s) *s = '\0';
        char mc2[PATH_MAX];
        join2(mc2, sizeof mc2, parent, ".minecraft");
        if (is_dir(mc2)) snprintf(work, sizeof work, "%s", parent);
        else {
            const char *home = getenv("HOME");
            snprintf(work, sizeof work, "%s", home ? home : "/");
        }
    }

    logf("=== 启动 HMCL ===");
    logf("Java: %s (major=%d)", java, major);
    logf("JavaFX: %s", fx_enabled ? "已启用（内置 JavaFX 21.0.8）" : "未启用（由 HMCL 自行处理）");
    logf("数据目录: %s", g_data_dir);
    logf("工作目录: %s", work);
    const char *dylib = getenv("DYLD_INSERT_LIBRARIES");
    logf("DYLD_INSERT_LIBRARIES: %s", dylib ? dylib : "<未设置>");
    logf("LSFGM_ENV: %s", getenv("LSFGM_ENV") ? getenv("LSFGM_ENV") : "<未设置>");

    /* ---- 启动子进程（完整继承环境变量，这是插帧注入能传下去的关键） ---- */
    pid_t pid = fork();
    if (pid < 0) {
        logf("fork 失败: %s", strerror(errno));
        alert_msg("启动失败", "无法创建子进程。");
        return 1;
    }
    if (pid == 0) {
        if (lockfd >= 0) close(lockfd);   /* 锁只由父进程持有 */
        int fd = open(g_log_file, O_WRONLY | O_CREAT | O_APPEND, 0644);
        if (fd >= 0) {
            dup2(fd, STDOUT_FILENO);
            dup2(fd, STDERR_FILENO);
            close(fd);
        }
        if (chdir(work) != 0) _exit(1);
        execv(java, args);
        _exit(127);
    }

    g_child = pid;
    signal(SIGTERM, on_signal);
    signal(SIGINT, on_signal);

    int st = 0;
    while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {}
    logf("HMCL 启动器进程退出 (status=%d)", st);

    /* HMCL 窗口关闭后游戏可能仍在运行：等游戏结束再退出，
       避免 MetalFrame 误判会话结束而中断插帧。 */
    for (int i = 0; i < 21600; i++) {   /* 最多等 12 小时 */
        char *pargv[] = { "/usr/bin/pgrep", "-f", "gameDir", NULL };
        char *penv[] = { "PATH=/usr/bin:/bin", NULL };
        char buf[256];
        int rc = spawn_capture(pargv, penv, buf, sizeof buf);
        if (rc != 0) break;             /* 没有游戏进程了 */
        sleep(2);
    }

    if (lockfd >= 0) close(lockfd);
    return 0;
}
