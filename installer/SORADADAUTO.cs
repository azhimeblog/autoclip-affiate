// SORADADAUTO.exe: installer + tray agent + updater in one file. Built with the C# compiler that ships with
// Windows (.NET Framework 4, C# 5): see installer/build.ps1. No third-party tools.
//
//   Not installed yet  -> installer window (or --quiet): Python (embeddable), ffmpeg, the app from the latest
//                         GitHub release, its Python packages, shortcuts, start-at-login.
//   Installed copy      -> tray agent: runs app.py hidden, restarts it if it dies, opens the UI as an app window,
//                         checks GitHub releases every 6 h and updates when the server is idle (rollback on failure).
//   --uninstall         -> removes the program, keeps the user's data unless asked.
//
// Layout: <root>\SORADADAUTO.exe, python\, ffmpeg\bin\, app\ (code + the user's data, as in a git checkout),
//         update\ (manifest of code files, backup for rollback), logs\, agent.ini.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

static class P
{
    public const string AgentVersion = "1.0.0";
    public const string Repo = "azhimeblog/autoclip-affiate";
    public const string PyVersion = "3.14.0";
    public const string Name = "SORADADAUTO";
    public const string SetupAsset = "SORADADAUTO-Setup.exe";

    public static string Exe { get { return Application.ExecutablePath; } }
    public static string DefaultRoot
    {
        get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), Name); }
    }

    [STAThread]
    static int Main(string[] args)
    {
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        var a = new Args(args);
        string here = Path.GetDirectoryName(Exe);
        try { File.Delete(Path.Combine(here, Name + ".old.exe")); } catch { }

        if (a.Has("--uninstall")) return Setup.Uninstall(here, a.Has("--quiet"));
        if (File.Exists(Path.Combine(here, "app", "app.py")) && !a.Has("--dir"))
        {
            bool fresh;
            var mutex = new Mutex(true, "Local\\SORADADAUTO_agent_" + here.GetHashCode().ToString("x"), out fresh);
            if (!fresh && a.Has("--after-update"))
            {   // the old agent is exiting after swapping in this exe: wait for it
                try { fresh = mutex.WaitOne(30000); } catch (AbandonedMutexException) { fresh = true; }
            }
            if (!fresh)
            {   // already running: ask it to open the window instead of starting a second agent
                try { File.WriteAllText(Path.Combine(here, "open.request"), "1"); } catch { }
                return 0;
            }
            Application.Run(new Agent(here, a));
            GC.KeepAlive(mutex);
            return 0;
        }
        var setup = new Setup(a.Get("--dir") ?? DefaultRoot, a);
        if (a.Has("--quiet"))
        {   // no window: write the progress to <root>\install.log
            Directory.CreateDirectory(setup.Root);
            string lf = Path.Combine(setup.Root, "install.log");
            return setup.Run(m => { try { File.AppendAllText(lf, m + Environment.NewLine, Encoding.UTF8); } catch { } }) ? 0 : 1;
        }
        var form = new SetupForm(setup);
        if (a.Get("--demo") != null) form.Shown += (o, e) => form.Demo(int.Parse(a.Get("--demo")));
        Application.Run(form);
        return 0;
    }
}

class Args
{
    readonly List<string> a;
    public Args(string[] args) { a = new List<string>(args); }
    public bool Has(string k) { return a.Contains(k); }
    public string Get(string k) { int i = a.IndexOf(k); return i >= 0 && i + 1 < a.Count ? a[i + 1] : null; }
}

// ---------- small shared helpers ----------
static class U
{
    public static string Http(string url, int timeoutMs)
    {
        var r = (HttpWebRequest)WebRequest.Create(url);
        r.UserAgent = "SORADADAUTO-agent";
        r.Timeout = timeoutMs;
        r.ReadWriteTimeout = timeoutMs;
        using (var resp = r.GetResponse())
        using (var s = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
            return s.ReadToEnd();
    }

    public static void Download(string url, string file, Action<string> log)
    {
        var r = (HttpWebRequest)WebRequest.Create(url);
        r.UserAgent = "SORADADAUTO-agent";
        r.Timeout = 60000;
        r.ReadWriteTimeout = 120000;
        string tmp = file + ".part";
        using (var resp = (HttpWebResponse)r.GetResponse())
        using (var src = resp.GetResponseStream())
        using (var dst = File.Create(tmp))
        {
            long total = resp.ContentLength, got = 0, shown = 0;
            var buf = new byte[1 << 16];
            int n;
            while ((n = src.Read(buf, 0, buf.Length)) > 0)
            {
                dst.Write(buf, 0, n);
                got += n;
                if (log != null && got - shown > 20L << 20)
                {
                    shown = got;
                    log("   ดาวน์โหลดแล้ว " + (got >> 20) + (total > 0 ? " / " + (total >> 20) : "") + " MB");
                }
            }
        }
        if (File.Exists(file)) File.Delete(file);
        File.Move(tmp, file);
    }

    public static int Run(string exe, string args, string dir, Action<string> log, Dictionary<string, string> env)
    {
        var psi = new ProcessStartInfo(exe, args);
        psi.WorkingDirectory = dir;
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;
        psi.StandardOutputEncoding = Encoding.UTF8;
        psi.StandardErrorEncoding = Encoding.UTF8;
        if (env != null) foreach (var kv in env) psi.EnvironmentVariables[kv.Key] = kv.Value;
        using (var p = Process.Start(psi))
        {
            DataReceivedEventHandler h = (s, e) => { if (e.Data != null && log != null) log("   " + e.Data); };
            p.OutputDataReceived += h;
            p.ErrorDataReceived += h;
            p.BeginOutputReadLine();
            p.BeginErrorReadLine();
            p.WaitForExit();
            return p.ExitCode;
        }
    }

    public static string Which(string exe)
    {
        foreach (var d in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))
        {
            try
            {
                string f = Path.Combine(d.Trim(), exe);
                if (d.Trim().Length > 0 && File.Exists(f)) return f;
            }
            catch { }
        }
        return null;
    }

    public static int[] Ver(string v)
    {
        var parts = (v ?? "").Trim().TrimStart('v', 'V').Split('.');
        var o = new int[3];
        for (int i = 0; i < 3 && i < parts.Length; i++) int.TryParse(new string(parts[i].TakeWhile(char.IsDigit).ToArray()), out o[i]);
        return o;
    }

    public static bool Newer(string a, string b)  // a > b
    {
        int[] x = Ver(a), y = Ver(b);
        for (int i = 0; i < 3; i++) if (x[i] != y[i]) return x[i] > y[i];
        return false;
    }

    public static string ReadText(string f) { try { return File.ReadAllText(f).Trim(); } catch { return ""; } }

    public static Dictionary<string, string> Ini(string f)
    {
        var d = new Dictionary<string, string>();
        try
        {
            foreach (var line in File.ReadAllLines(f))
            {
                int i = line.IndexOf('=');
                if (i > 0 && !line.TrimStart().StartsWith("#")) d[line.Substring(0, i).Trim()] = line.Substring(i + 1).Trim();
            }
        }
        catch { }
        return d;
    }

    public static string Chrome()
    {
        foreach (var v in new[] { "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA" })
        {
            string b = Environment.GetEnvironmentVariable(v);
            if (string.IsNullOrEmpty(b)) continue;
            string f = Path.Combine(b, "Google", "Chrome", "Application", "chrome.exe");
            if (File.Exists(f)) return f;
        }
        return null;
    }
}

// ---------- release zips: the app's code files only; the user's data next to them is never touched ----------
static class Code
{
    // Latest release on GitHub: (version, zip url, setup.exe url or null). Null when there is none.
    public static string[] Latest()
    {
        var js = new JavaScriptSerializer();
        var rel = js.Deserialize<Dictionary<string, object>>(
            U.Http("https://api.github.com/repos/" + P.Repo + "/releases/latest", 30000));
        string tag = (string)rel["tag_name"];
        string setup = null;
        object assets;
        if (rel.TryGetValue("assets", out assets))
            foreach (var o in (System.Collections.ArrayList)assets)
            {
                var d = (Dictionary<string, object>)o;
                if ((string)d["name"] == P.SetupAsset) setup = (string)d["browser_download_url"];
            }
        return new[] { tag.TrimStart('v'), "https://github.com/" + P.Repo + "/archive/refs/tags/" + tag + ".zip", setup };
    }

    static string Strip(string entry)
    {   // GitHub zips have one top folder (repo-tag/); local test zips may not
        entry = entry.Replace('\\', '/');
        return entry;
    }

    // Entries of the zip as (relative path, entry), without the single top folder if there is one.
    public static List<KeyValuePair<string, ZipArchiveEntry>> Files(ZipArchive z)
    {
        var all = z.Entries.Where(e => !string.IsNullOrEmpty(e.Name)).ToList();
        string top = null;
        var firsts = all.Select(e => Strip(e.FullName).Split('/')[0]).Distinct().ToList();
        if (firsts.Count == 1 && all.All(e => Strip(e.FullName).Contains("/"))) top = firsts[0] + "/";
        var o = new List<KeyValuePair<string, ZipArchiveEntry>>();
        foreach (var e in all)
        {
            string rel = Strip(e.FullName);
            if (top != null) rel = rel.Substring(top.Length);
            if (rel.Length == 0 || rel.Contains("..") || Path.IsPathRooted(rel) || rel.Contains(":")) continue;
            o.Add(new KeyValuePair<string, ZipArchiveEntry>(rel, e));
        }
        return o;
    }

    public static string VersionIn(string zip)
    {
        using (var z = ZipFile.OpenRead(zip))
            foreach (var f in Files(z))
                if (f.Key == "VERSION")
                    using (var r = new StreamReader(f.Value.Open())) return r.ReadToEnd().Trim();
        return "";
    }

    public static string FileIn(string zip, string name)
    {
        using (var z = ZipFile.OpenRead(zip))
            foreach (var f in Files(z))
                if (f.Key == name)
                    using (var r = new StreamReader(f.Value.Open())) return r.ReadToEnd().Trim();
        return null;
    }

    // Write the zip's files into app\, saving what they replace in update\backup so Rollback() can undo it.
    public static void Apply(string root, string zip)
    {
        string app = Path.Combine(root, "app"), upd = Path.Combine(root, "update"), bak = Path.Combine(upd, "backup");
        Directory.CreateDirectory(app);
        Directory.CreateDirectory(upd);
        if (Directory.Exists(bak)) Directory.Delete(bak, true);
        Directory.CreateDirectory(bak);
        string manifest = Path.Combine(upd, "manifest.txt");
        var old = File.Exists(manifest) ? new HashSet<string>(File.ReadAllLines(manifest)) : new HashSet<string>();
        var added = new List<string>();
        var now = new List<string>();
        using (var z = ZipFile.OpenRead(zip))
        {
            foreach (var f in Files(z))
            {
                string dst = Path.Combine(app, f.Key.Replace('/', '\\'));
                if (File.Exists(dst))
                {
                    string b = Path.Combine(bak, f.Key.Replace('/', '\\'));
                    Directory.CreateDirectory(Path.GetDirectoryName(b));
                    File.Copy(dst, b, true);
                }
                else added.Add(f.Key);
                Directory.CreateDirectory(Path.GetDirectoryName(dst));
                f.Value.ExtractToFile(dst, true);
                now.Add(f.Key);
            }
        }
        var nowSet = new HashSet<string>(now);
        foreach (var gone in old.Where(x => !nowSet.Contains(x)))
        {   // code files dropped by this version: keep a copy for rollback, then remove
            string src = Path.Combine(app, gone.Replace('/', '\\'));
            if (!File.Exists(src)) continue;
            string b = Path.Combine(bak, gone.Replace('/', '\\'));
            Directory.CreateDirectory(Path.GetDirectoryName(b));
            File.Copy(src, b, true);
            File.Delete(src);
        }
        File.WriteAllLines(Path.Combine(upd, "added.txt"), added);
        if (File.Exists(manifest)) File.Copy(manifest, Path.Combine(upd, "manifest.prev.txt"), true);
        File.WriteAllLines(manifest, now);
    }

    public static void Rollback(string root)
    {
        string app = Path.Combine(root, "app"), upd = Path.Combine(root, "update"), bak = Path.Combine(upd, "backup");
        foreach (var rel in U.ReadText(Path.Combine(upd, "added.txt")).Split('\n'))
        {
            string f = Path.Combine(app, rel.Trim().Replace('/', '\\'));
            if (rel.Trim().Length > 0 && File.Exists(f)) File.Delete(f);
        }
        if (Directory.Exists(bak))
            foreach (var f in Directory.GetFiles(bak, "*", SearchOption.AllDirectories))
            {
                string dst = Path.Combine(app, f.Substring(bak.Length + 1));
                Directory.CreateDirectory(Path.GetDirectoryName(dst));
                File.Copy(f, dst, true);
            }
        string prev = Path.Combine(upd, "manifest.prev.txt");
        if (File.Exists(prev)) File.Copy(prev, Path.Combine(upd, "manifest.txt"), true);
    }
}

// ---------- installer ----------
class Setup
{
    public readonly string Root;
    readonly Args a;
    public bool Test { get { return a.Has("--test"); } }
    public string Py { get { return Path.Combine(Root, "python", "python.exe"); } }

    public Setup(string root, Args args) { Root = Path.GetFullPath(root); a = args; }

    public bool Run(Action<string> log)
    {
        try
        {
            Directory.CreateDirectory(Root);
            string dl = Path.Combine(Root, "downloads");
            Directory.CreateDirectory(dl);

            log("1/6 Python " + P.PyVersion);
            if (!File.Exists(Py))
            {
                string z = Path.Combine(dl, "python.zip");
                U.Download("https://www.python.org/ftp/python/" + P.PyVersion + "/python-" + P.PyVersion + "-embed-amd64.zip", z, log);
                ZipFile.ExtractToDirectory(z, Path.Combine(Root, "python"));
                string pth = Directory.GetFiles(Path.Combine(Root, "python"), "python*._pth")[0];
                var lines = File.ReadAllLines(pth).Select(l => l.Trim() == "#import site" ? "import site" : l).ToList();
                lines.Insert(0, "Lib\\site-packages");
                lines.Insert(0, "..\\app");  // app.py's own folder, so `import auto` etc. work
                File.WriteAllLines(pth, lines);
                string gp = Path.Combine(dl, "get-pip.py");
                U.Download("https://bootstrap.pypa.io/get-pip.py", gp, log);
                if (U.Run(Py, "\"" + gp + "\" --no-warn-script-location", Root, log, null) != 0) throw new Exception("ลง pip ไม่สำเร็จ");
            }
            else log("   มีอยู่แล้ว");

            log("2/6 ffmpeg");
            string ff = Path.Combine(Root, "ffmpeg", "bin", "ffmpeg.exe");
            if (File.Exists(ff)) log("   มีอยู่แล้ว");
            else if (U.Which("ffmpeg.exe") != null && !a.Has("--own-ffmpeg")) log("   ใช้ ffmpeg ที่มีในเครื่อง: " + U.Which("ffmpeg.exe"));
            else
            {
                string z = Path.Combine(dl, "ffmpeg.zip");
                U.Download("https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip", z, log);
                using (var zip = ZipFile.OpenRead(z))
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(ff));
                    foreach (var e in zip.Entries.Where(x => x.FullName.Contains("/bin/") && x.Name.EndsWith(".exe")))
                        e.ExtractToFile(Path.Combine(Path.GetDirectoryName(ff), e.Name), true);
                }
            }

            log("3/6 ตัวโปรแกรม");
            string appZip = a.Get("--zip");
            if (appZip == null)
            {
                var latest = Code.Latest();
                log("   เวอร์ชันล่าสุด " + latest[0]);
                appZip = Path.Combine(dl, "app.zip");
                U.Download(latest[1], appZip, log);
            }
            Code.Apply(Root, appZip);
            log("   ติดตั้งเวอร์ชัน " + U.ReadText(Path.Combine(Root, "app", "VERSION")));

            log("4/6 แพ็กเกจ Python (ครั้งแรกใช้เวลาหลายนาที)");
            if (Pip(Root, log, a.Has("--no-gpu")) != 0) throw new Exception("ลงแพ็กเกจ Python ไม่สำเร็จ");

            log("5/6 ทางลัดและเปิดเองตอนเปิดเครื่อง");
            string exe = Path.Combine(Root, P.Name + ".exe");
            if (!string.Equals(Path.GetFullPath(P.Exe), exe, StringComparison.OrdinalIgnoreCase)) File.Copy(P.Exe, exe, true);
            File.WriteAllText(Path.Combine(Root, "agent.ini"),
                "# SORADADAUTO agent settings\r\nport=" + (a.Get("--port") ?? "5177") + "\r\n" + (Test ? "test=1\r\n" : ""));
            if (!Test)
            {
                Shortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), P.Name + ".lnk"), exe);
                string sm = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), P.Name + ".lnk");
                Shortcut(sm, exe);
                using (var k = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run"))
                    k.SetValue(P.Name, "\"" + exe + "\" --tray");
                using (var k = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\" + P.Name))
                {
                    k.SetValue("DisplayName", P.Name);
                    k.SetValue("DisplayVersion", U.ReadText(Path.Combine(Root, "app", "VERSION")));
                    k.SetValue("Publisher", "SORADAD");
                    k.SetValue("InstallLocation", Root);
                    k.SetValue("DisplayIcon", exe);
                    k.SetValue("UninstallString", "\"" + exe + "\" --uninstall");
                    k.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                }
            }

            log("6/6 ตรวจเครื่อง");
            if (U.Chrome() == null) log("   ⚠ ไม่เจอ Google Chrome — ลง Chrome ก่อนใช้งาน (โปรแกรมทำงานผ่าน Chrome)");
            else log("   Google Chrome พร้อม");
            if (string.IsNullOrEmpty(Environment.GetEnvironmentVariable("GEMINI_API_KEY", EnvironmentVariableTarget.User)))
                log("   (ไม่บังคับ) ยังไม่มีคีย์ GEMINI_API_KEY สำหรับเสียงพากย์ Google — ใช้เสียง meta.ai ได้เลย");
            try { Directory.Delete(dl, true); } catch { }
            log("✓ ติดตั้งเสร็จ");
            return true;
        }
        catch (Exception e)
        {
            log("✗ ติดตั้งไม่สำเร็จ: " + e.Message);
            return false;
        }
    }

    // requirements.txt, plus the NVIDIA libraries for fast subtitles when the machine has an NVIDIA card
    public static int Pip(string root, Action<string> log, bool noGpu)
    {
        string py = Path.Combine(root, "python", "python.exe");
        int rc = U.Run(py, "-m pip install --disable-pip-version-check --no-warn-script-location -r requirements.txt",
                       Path.Combine(root, "app"), log, null);
        if (rc != 0 || noGpu) return rc;
        string smi = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "nvidia-smi.exe");
        if (File.Exists(smi) || U.Which("nvidia-smi.exe") != null)
        {
            log("   เจอการ์ดจอ NVIDIA: ลงตัวเร่งทำซับด้วยการ์ดจอ (ไฟล์ใหญ่ ~1-2 GB)");
            U.Run(py, "-m pip install --disable-pip-version-check --no-warn-script-location nvidia-cublas-cu12 \"nvidia-cudnn-cu12==9.*\"",
                  Path.Combine(root, "app"), log, null);  // optional: without it subtitles run on the CPU
        }
        return 0;
    }

    static void Shortcut(string lnk, string exe)
    {
        var t = Type.GetTypeFromProgID("WScript.Shell");
        dynamic sh = Activator.CreateInstance(t);
        dynamic s = sh.CreateShortcut(lnk);
        s.TargetPath = exe;
        s.Arguments = "--open";
        s.WorkingDirectory = Path.GetDirectoryName(exe);
        s.IconLocation = exe + ",0";
        s.Description = "SORADADAUTO";
        s.Save();
    }

    public static int Uninstall(string root, bool quiet)
    {
        if (!quiet && MessageBox.Show("ถอนการติดตั้ง SORADADAUTO?\n\nสต็อกสินค้า คลิป และคิวโพสต์ในเครื่องจะยังเก็บไว้ในโฟลเดอร์\n" + root + "\\app",
                P.Name, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return 1;
        foreach (var p in Process.GetProcessesByName(P.Name))
            if (p.Id != Process.GetCurrentProcess().Id) try { p.Kill(); } catch { }
        foreach (var p in Process.GetProcessesByName("python"))
            try { if (p.MainModule.FileName.StartsWith(Path.Combine(root, "python"), StringComparison.OrdinalIgnoreCase)) p.Kill(); } catch { }
        try { Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run", true).DeleteValue(P.Name, false); } catch { }
        try { Registry.CurrentUser.DeleteSubKeyTree(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\" + P.Name, false); } catch { }
        foreach (var lnk in new[] {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), P.Name + ".lnk"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), P.Name + ".lnk") })
            try { File.Delete(lnk); } catch { }
        Thread.Sleep(1500);
        // program files only: the code listed in the manifest, Python, ffmpeg, logs; data in app\ stays
        foreach (var rel in U.ReadText(Path.Combine(root, "update", "manifest.txt")).Split('\n'))
            try { if (rel.Trim().Length > 0) File.Delete(Path.Combine(root, "app", rel.Trim().Replace('/', '\\'))); } catch { }
        foreach (var d in new[] { "python", "ffmpeg", "update", "logs" })
            for (int i = 0; i < 10 && Directory.Exists(Path.Combine(root, d)); i++)
            {   // files of just-stopped processes can stay locked for a moment
                try { Directory.Delete(Path.Combine(root, d), true); } catch { Thread.Sleep(1000); }
            }
        try
        {   // code folders left empty (docs, fonts, tools...); folders with the user's files stay
            foreach (var d in Directory.GetDirectories(Path.Combine(root, "app"), "*", SearchOption.AllDirectories).OrderByDescending(x => x.Length))
                if (!Directory.EnumerateFileSystemEntries(d).Any()) Directory.Delete(d);
        }
        catch { }
        // this exe is running: delete it a moment after exit
        Process.Start(new ProcessStartInfo("cmd.exe", "/c timeout /t 3 /nobreak >nul & del /f /q \"" + Path.Combine(root, P.Name + ".exe")
            + "\" \"" + Path.Combine(root, "agent.ini") + "\"") { CreateNoWindow = true, UseShellExecute = false });
        if (!quiet) MessageBox.Show("ถอนการติดตั้งแล้ว ข้อมูลของคุณยังอยู่ที่\n" + root + "\\app", P.Name);
        return 0;
    }
}

class SetupForm : Form
{
    static readonly Color Orange = Color.FromArgb(228, 87, 46), Ink = Color.FromArgb(34, 34, 34), Grey = Color.FromArgb(120, 120, 120);
    static readonly string[] StepNames = { "Python", "ffmpeg (ตัดต่อวิดีโอ)", "ตัวโปรแกรม SORADADAUTO", "ไลบรารี (ทำซับ ควบคุม Chrome)",
                                           "ทางลัด และเปิดเองตอนเปิดเครื่อง", "ตรวจความพร้อมของเครื่อง" };
    readonly Setup setup;
    readonly Label[] steps = new Label[6];
    readonly Label now = new Label();
    readonly TextBox box = new TextBox();
    readonly Button go = new Button();
    readonly ProgressBar bar = new ProgressBar();
    readonly LinkLabel more = new LinkLabel();
    int cur = -1;
    bool done;

    public SetupForm(Setup s)
    {
        setup = s;
        Text = "ติดตั้ง SORADADAUTO";
        try { Icon = Icon.ExtractAssociatedIcon(P.Exe); } catch { }
        ClientSize = new Size(560, 470);
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.White;
        Font = new Font("Leelawadee UI", 10f);

        var head = new Panel { Dock = DockStyle.Top, Height = 92, BackColor = Orange };
        var logo = new PictureBox { Location = new Point(22, 20), Size = new Size(52, 52), SizeMode = PictureBoxSizeMode.Zoom };
        try { logo.Image = new Icon(Icon, 64, 64).ToBitmap(); } catch { }
        var title = new Label { Text = "SORADADAUTO", Font = new Font("Leelawadee UI", 20f, FontStyle.Bold), ForeColor = Color.White,
                                AutoSize = true, Location = new Point(84, 14), BackColor = Color.Transparent };
        var sub = new Label { Text = "ทำคลิปขายของ ตั้งเวลาโพสต์ คอมเมนต์ลิงก์ อัตโนมัติ", ForeColor = Color.FromArgb(255, 232, 222),
                              AutoSize = true, Location = new Point(88, 56), BackColor = Color.Transparent };
        head.Controls.AddRange(new Control[] { logo, title, sub });

        var where = new Label { Text = "ติดตั้งที่  " + s.Root, ForeColor = Grey, AutoEllipsis = true, Font = new Font("Leelawadee UI", 9f),
                                Location = new Point(24, 104), Size = new Size(512, 20) };
        var hint = new Label { Text = "ต้องต่ออินเทอร์เน็ต ใช้เวลาราว 5–15 นาที ระหว่างนี้ใช้คอมทำอย่างอื่นได้", ForeColor = Grey,
                               Font = new Font("Leelawadee UI", 9f), Location = new Point(24, 124), Size = new Size(512, 20) };
        Controls.AddRange(new Control[] { head, where, hint });
        for (int i = 0; i < 6; i++)
        {
            steps[i] = new Label { Text = "○   " + StepNames[i], ForeColor = Grey, Location = new Point(28, 158 + i * 30), Size = new Size(500, 26),
                                   Font = new Font("Leelawadee UI", 10.5f) };
            Controls.Add(steps[i]);
        }
        now.Location = new Point(24, 344); now.Size = new Size(512, 20); now.ForeColor = Grey; now.AutoEllipsis = true;
        now.Font = new Font("Leelawadee UI", 9f);
        bar.Location = new Point(24, 368); bar.Size = new Size(512, 8); bar.Maximum = 60; bar.Style = ProgressBarStyle.Continuous;
        more.Text = "ดูรายละเอียด"; more.Location = new Point(24, 422); more.AutoSize = true; more.LinkColor = Grey;
        more.LinkClicked += (o, e) => ToggleLog();
        go.Text = "ติดตั้ง"; go.Location = new Point(376, 410); go.Size = new Size(160, 42);
        go.BackColor = Orange; go.ForeColor = Color.White; go.FlatStyle = FlatStyle.Flat; go.FlatAppearance.BorderSize = 0;
        go.Font = new Font("Leelawadee UI", 11f, FontStyle.Bold); go.Cursor = Cursors.Hand;
        box.Multiline = true; box.ReadOnly = true; box.ScrollBars = ScrollBars.Vertical; box.Visible = false;
        box.Location = new Point(24, 150); box.Size = new Size(512, 220); box.Font = new Font("Consolas", 8.5f); box.BackColor = Color.FromArgb(248, 248, 248);
        Controls.AddRange(new Control[] { now, bar, more, go, box });
        box.BringToFront();
        go.Click += OnGo;
        AcceptButton = go;
    }

    void ToggleLog()
    {
        box.Visible = !box.Visible;
        more.Text = box.Visible ? "ซ่อนรายละเอียด" : "ดูรายละเอียด";
    }

    void Mark(int i, string sign, Color c)
    {
        steps[i].Text = sign + "   " + StepNames[i];
        steps[i].ForeColor = c;
        steps[i].Font = new Font("Leelawadee UI", 10.5f, sign == "●" ? FontStyle.Bold : FontStyle.Regular);
    }

    void Log(string m)
    {
        if (InvokeRequired) { BeginInvoke(new Action<string>(Log), m); return; }
        box.AppendText(m + Environment.NewLine);
        if (m.Length > 2 && char.IsDigit(m[0]) && m[1] == '/')
        {
            int i = m[0] - '1';
            if (cur >= 0) Mark(cur, "✓", Color.FromArgb(46, 140, 70));
            cur = i;
            Mark(i, "●", Ink);
            bar.Value = Math.Min(bar.Maximum, i * 10 + 2);
            now.Text = "";
        }
        else if (m.StartsWith("✓"))
        {
            if (cur >= 0) Mark(cur, "✓", Color.FromArgb(46, 140, 70));
            bar.Value = bar.Maximum;
            now.Text = "ติดตั้งเสร็จแล้ว — โปรแกรมจะอยู่ที่ไอคอนข้างนาฬิกา และเปิดเองตอนเปิดเครื่อง";
            now.ForeColor = Color.FromArgb(46, 140, 70);
        }
        else if (m.StartsWith("✗"))
        {
            if (cur >= 0) Mark(cur, "✗", Color.FromArgb(198, 40, 40));
            now.Text = m.Substring(1).Trim();
            now.ForeColor = Color.FromArgb(198, 40, 40);
        }
        else
        {
            string t = m.Trim();
            if (t.Length > 0) now.Text = t;
            if (t.StartsWith("⚠")) { now.ForeColor = Color.FromArgb(180, 100, 0); }
            if (cur >= 0 && bar.Value < cur * 10 + 9) bar.Value++;
        }
    }

    void OnGo(object sender, EventArgs e)
    {
        if (done)
        {
            Process.Start(new ProcessStartInfo(Path.Combine(setup.Root, P.Name + ".exe"), "--open") { WorkingDirectory = setup.Root });
            Close();
            return;
        }
        go.Enabled = false; go.Text = "กำลังติดตั้ง…"; go.BackColor = Color.FromArgb(240, 160, 130);
        for (int i = 0; i < 6; i++) Mark(i, "○", Grey);
        cur = -1; bar.Value = 0;
        new Thread(() =>
        {
            bool ok = setup.Run(Log);
            BeginInvoke(new Action(() =>
            {
                go.Enabled = true; go.BackColor = Orange;
                if (ok) { done = true; go.Text = "เปิดโปรแกรม"; }
                else go.Text = "ลองใหม่";
            }));
        }) { IsBackground = true }.Start();
    }

    // for screenshots in the docs: show the window as it looks part-way through
    public void Demo(int step)
    {
        for (int i = 0; i < 6; i++)
            if (i < step) Mark(i, "✓", Color.FromArgb(46, 140, 70));
            else if (i == step) Mark(i, "●", Ink);
        bar.Value = Math.Min(bar.Maximum, step * 10 + 6);
        now.Text = step < 6 ? "ดาวน์โหลดแล้ว 120 / 260 MB" : "ติดตั้งเสร็จแล้ว";
        if (step >= 6) { go.Text = "เปิดโปรแกรม"; now.ForeColor = Color.FromArgb(46, 140, 70); }
        else { go.Text = "กำลังติดตั้ง…"; go.BackColor = Color.FromArgb(240, 160, 130); }
    }
}

// ---------- tray agent ----------
class Agent : ApplicationContext
{
    readonly string root, app, py, logDir;
    readonly Args args;
    readonly Dictionary<string, string> ini;
    readonly int port;
    readonly NotifyIcon tray = new NotifyIcon();
    readonly ToolStripMenuItem status = new ToolStripMenuItem();
    readonly SynchronizationContext ui;
    readonly object srvLock = new object();
    Process srv;
    volatile bool stopping, updating;
    readonly List<DateTime> crashes = new List<DateTime>();
    StreamWriter serverLog;
    System.Threading.Timer updateTimer, openTimer;

    public Agent(string root, Args a)
    {
        this.root = root; args = a;
        app = Path.Combine(root, "app");
        py = Path.Combine(root, "python", "python.exe");
        logDir = Path.Combine(root, "logs");
        Directory.CreateDirectory(logDir);
        ini = U.Ini(Path.Combine(root, "agent.ini"));
        port = ini.ContainsKey("port") ? int.Parse(ini["port"]) : 5177;
        ui = SynchronizationContext.Current ?? new WindowsFormsSynchronizationContext();

        tray.Icon = Icon.ExtractAssociatedIcon(P.Exe);
        tray.Text = "SORADADAUTO";
        var menu = new ContextMenuStrip();
        var open = new ToolStripMenuItem("เปิด SORADADAUTO", null, (s, e) => OpenUi());
        open.Font = new Font(open.Font, FontStyle.Bold);
        menu.Items.Add(open);
        menu.Items.Add(new ToolStripSeparator());
        status.Enabled = false;
        menu.Items.Add(status);
        menu.Items.Add("ตรวจอัปเดตตอนนี้", null, (s, e) => ThreadPool.QueueUserWorkItem(_ => CheckUpdate(true)));
        menu.Items.Add("รีสตาร์ทระบบ", null, (s, e) => ThreadPool.QueueUserWorkItem(_ => { StopServer(); StartServer(); }));
        menu.Items.Add("เปิดโฟลเดอร์ข้อมูล", null, (s, e) => Process.Start("explorer.exe", "\"" + app + "\""));
        menu.Items.Add("ดูบันทึกการทำงาน (log)", null, (s, e) => Process.Start("notepad.exe", "\"" + Path.Combine(logDir, "server.log") + "\""));
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("ปิด SORADADAUTO", null, (s, e) => Quit());
        tray.ContextMenuStrip = menu;
        tray.DoubleClick += (s, e) => OpenUi();
        tray.Visible = true;
        SetStatus("กำลังเริ่ม…");

        StartServer();
        bool openNow = a.Has("--open") || !a.Has("--tray");
        if (ini.ContainsKey("test")) openNow = false;
        if (openNow) ThreadPool.QueueUserWorkItem(_ => { if (WaitUp(90)) ui.Post(__ => OpenUi(), null); });
        if (a.Has("--after-update")) Balloon("อัปเดตเป็นเวอร์ชัน " + Ver() + " แล้ว");

        int delay = ini.ContainsKey("check_delay") ? int.Parse(ini["check_delay"]) : 90;
        updateTimer = new System.Threading.Timer(_ => CheckUpdate(false), null, delay * 1000, 6 * 3600 * 1000);
        // a second launch (shortcut) leaves open.request: open the window
        openTimer = new System.Threading.Timer(_ =>
        {
            string f = Path.Combine(root, "open.request");
            if (File.Exists(f)) { try { File.Delete(f); } catch { } ui.Post(__ => OpenUi(), null); }
        }, null, 1000, 1000);
    }

    string Url { get { return "http://127.0.0.1:" + port + "/"; } }
    string Ver() { return U.ReadText(Path.Combine(app, "VERSION")); }

    void SetStatus(string s)
    {
        ui.Post(_ =>
        {
            status.Text = "v" + Ver() + " · " + s;
            string t = "SORADADAUTO v" + Ver() + " · " + s;
            tray.Text = t.Length > 63 ? t.Substring(0, 63) : t;
        }, null);
    }

    void Balloon(string m)
    {
        ui.Post(_ => tray.ShowBalloonTip(6000, "SORADADAUTO", m, ToolTipIcon.Info), null);
    }

    void Log(string m)
    {
        lock (srvLock)
        {
            try
            {
                if (serverLog == null)
                {
                    string f = Path.Combine(logDir, "server.log");
                    if (File.Exists(f) && new FileInfo(f).Length > 8 << 20) File.Copy(f, f + ".1", true);
                    serverLog = new StreamWriter(f, !(File.Exists(f) && new FileInfo(f).Length > 8 << 20), new UTF8Encoding(false));
                    serverLog.AutoFlush = true;
                }
                serverLog.WriteLine(DateTime.Now.ToString("MM-dd HH:mm:ss ") + m);
            }
            catch { }
        }
    }

    public void StartServer()
    {
        lock (srvLock)
        {
            if (srv != null && !srv.HasExited) return;
            stopping = false;
            var psi = new ProcessStartInfo(py, "-X utf8 app.py");
            psi.WorkingDirectory = app;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.StandardOutputEncoding = Encoding.UTF8;
            psi.StandardErrorEncoding = Encoding.UTF8;
            var env = psi.EnvironmentVariables;
            env["AC_AGENT"] = "1";
            env["AC_NOBROWSER"] = "1";
            env["AC_PORT"] = port.ToString();
            env["PYTHONUNBUFFERED"] = "1";
            env["PYTHONIOENCODING"] = "utf-8";
            if (ini.ContainsKey("test")) env["AC_NO_TICKERS"] = "1";
            env["PATH"] = Path.Combine(root, "ffmpeg", "bin") + ";" + Path.Combine(root, "python") + ";" +
                          Path.Combine(root, "python", "Scripts") + ";" + env["PATH"];
            try
            {
                srv = Process.Start(psi);
            }
            catch (Exception e)
            {
                Log("start failed: " + e.Message);
                SetStatus("เริ่มไม่ได้");
                return;
            }
            var me = srv;
            me.OutputDataReceived += (s, e) => { if (e.Data != null) Log(e.Data); };
            me.ErrorDataReceived += (s, e) => { if (e.Data != null) Log(e.Data); };
            me.BeginOutputReadLine();
            me.BeginErrorReadLine();
            me.EnableRaisingEvents = true;
            me.Exited += (s, e) => OnExit(me);
            Log("=== server started (v" + Ver() + ", pid " + me.Id + ")");
        }
        if (!updating) ThreadPool.QueueUserWorkItem(_ => { if (WaitUp(90)) SetStatus("ทำงานอยู่"); });
    }

    void OnExit(Process p)
    {
        Log("=== server exited (code " + (p.HasExited ? p.ExitCode : -1) + ")");
        if (stopping || updating) return;
        lock (crashes)
        {
            crashes.Add(DateTime.Now);
            crashes.RemoveAll(t => (DateTime.Now - t).TotalMinutes > 10);
            if (crashes.Count >= 5)
            {
                SetStatus("หยุดทำงาน — ดู log");
                Balloon("ระบบหยุดทำงานซ้ำหลายครั้ง คลิกขวาที่ไอคอน → ดูบันทึกการทำงาน หรือ รีสตาร์ทระบบ");
                return;
            }
        }
        SetStatus("กำลังเริ่มใหม่…");
        Thread.Sleep(3000);
        if (!stopping && !updating) StartServer();
    }

    public void StopServer()
    {
        Process p;
        lock (srvLock) { stopping = true; p = srv; }
        if (p == null || p.HasExited) return;
        try { p.Kill(); p.WaitForExit(15000); } catch { }  // python only: Chrome is detached and keeps running
        SetStatus("หยุดแล้ว");
    }

    bool Up()
    {
        try { U.Http(Url + "api/activity?since=" + int.MaxValue, 5000); return true; } catch { return false; }
    }

    bool WaitUp(int seconds)
    {
        var end = DateTime.Now.AddSeconds(seconds);
        while (DateTime.Now < end) { if (Up()) return true; Thread.Sleep(1000); }
        return false;
    }

    // Start the server and wait until it answers. False as soon as it exits or after `seconds`. While this runs
    // the crash watcher does not restart it (updating is true).
    bool StartAndVerify(int seconds)
    {
        updating = true;
        StartServer();
        Process p;
        lock (srvLock) p = srv;
        var end = DateTime.Now.AddSeconds(seconds);
        bool ok = false;
        while (DateTime.Now < end)
        {
            if (Up()) { ok = true; break; }
            if (p == null || p.HasExited) break;
            Thread.Sleep(1000);
        }
        updating = false;
        return ok;
    }

    bool Idle()
    {
        try
        {
            var d = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(U.Http(Url + "api/activity?since=" + int.MaxValue, 8000));
            var q = d["queued"] as System.Collections.ArrayList;
            return d["running"] == null && (q == null || q.Count == 0);
        }
        catch { return false; }
    }

    void OpenUi()
    {
        string[] edges = {
            Path.Combine(Environment.GetEnvironmentVariable("ProgramFiles(x86)") ?? "", @"Microsoft\Edge\Application\msedge.exe"),
            Path.Combine(Environment.GetEnvironmentVariable("ProgramFiles") ?? "", @"Microsoft\Edge\Application\msedge.exe") };
        string edge = edges.FirstOrDefault(File.Exists);
        try
        {
            if (edge != null) Process.Start(edge, "--app=" + Url + " --window-size=1360,900");
            else Process.Start(Url);
        }
        catch { Process.Start(Url); }
    }

    // ---- updates ----
    readonly object updLock = new object();

    void CheckUpdate(bool manual)
    {
        if (!Monitor.TryEnter(updLock)) return;
        try
        {
            string latestVer, zipUrl, setupUrl, zip;
            string dl = Path.Combine(root, "update");
            Directory.CreateDirectory(dl);
            if (ini.ContainsKey("source"))  // test hook: a local release zip
            {
                zip = ini["source"];
                latestVer = Code.VersionIn(zip);
                setupUrl = null;
                zipUrl = null;
            }
            else
            {
                string[] l;
                try { l = Code.Latest(); }
                catch (Exception e)
                {
                    Log("update check failed: " + e.Message);
                    if (manual) Balloon("ตรวจอัปเดตไม่ได้ (เน็ตหรือ GitHub) — ลองใหม่ทีหลัง");
                    return;
                }
                latestVer = l[0]; zipUrl = l[1]; setupUrl = l[2];
                zip = Path.Combine(dl, "next.zip");
            }
            string badFile = Path.Combine(root, "update", "bad.txt");
            if (U.ReadText(badFile) == latestVer)
            {   // this release already failed to start here: wait for the next one
                if (manual) Balloon("เวอร์ชัน v" + latestVer + " เปิดไม่ขึ้นในเครื่องนี้ รอเวอร์ชันถัดไป");
                return;
            }
            if (!U.Newer(latestVer, Ver()))
            {
                if (manual) Balloon("เป็นเวอร์ชันล่าสุดแล้ว (v" + Ver() + ")");
                return;
            }
            Log("update available: " + latestVer);
            if (zipUrl != null) U.Download(zipUrl, zip, null);
            SetStatus("มีเวอร์ชันใหม่ v" + latestVer + " — รอให้ว่าง");
            if (manual) Balloon("มีเวอร์ชันใหม่ v" + latestVer + " จะอัปเดตเมื่อไม่มีงานค้าง");
            while (!Idle()) { Thread.Sleep(60000); if (!Up()) break; }

            string oldReq = U.ReadText(Path.Combine(app, "requirements.txt"));
            string oldVer = Ver();
            updating = true;
            SetStatus("กำลังอัปเดต…");
            StopServer();
            try
            {
                Code.Apply(root, zip);
                if (U.ReadText(Path.Combine(app, "requirements.txt")) != oldReq)
                    Setup.Pip(root, Log, true);
            }
            catch (Exception e)
            {
                Log("update apply failed: " + e.Message);
                Code.Rollback(root);
            }
            if (!StartAndVerify(120))
            {
                Log("new version did not start: rolling back to " + oldVer);
                File.WriteAllText(badFile, latestVer);
                updating = true;
                StopServer();
                Code.Rollback(root);
                updating = false;
                StartServer();
                Balloon("อัปเดต v" + latestVer + " ไม่สำเร็จ ใช้เวอร์ชันเดิม v" + oldVer + " ต่อ");
                return;
            }
            Log("updated " + oldVer + " -> " + Ver());
            SetStatus("ทำงานอยู่");
            Balloon("อัปเดตเป็นเวอร์ชัน " + Ver() + " แล้ว");
            SelfUpdate(zip, setupUrl);
        }
        catch (Exception e)
        {
            updating = false;
            Log("update error: " + e);
        }
        finally { Monitor.Exit(updLock); }
    }

    // A new release may carry a new agent too (installer/AGENT_VERSION): swap the exe and restart the agent.
    void SelfUpdate(string zip, string setupUrl)
    {
        string want = Code.FileIn(zip, "installer/AGENT_VERSION");
        if (want == null || setupUrl == null || !U.Newer(want, P.AgentVersion)) return;
        string exe = Path.Combine(root, P.Name + ".exe"), fresh = Path.Combine(root, P.Name + ".new.exe");
        U.Download(setupUrl, fresh, null);
        File.Move(exe, Path.Combine(root, P.Name + ".old.exe"));  // a running exe can be renamed, not overwritten
        File.Move(fresh, exe);
        Log("agent " + P.AgentVersion + " -> " + want);
        StopServer();
        Process.Start(new ProcessStartInfo(exe, "--tray --after-update") { WorkingDirectory = root });
        ui.Post(_ => { tray.Visible = false; ExitThread(); Environment.Exit(0); }, null);
    }

    void Quit()
    {
        StopServer();
        tray.Visible = false;
        ExitThread();
    }
}
