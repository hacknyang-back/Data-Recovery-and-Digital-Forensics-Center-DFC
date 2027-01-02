// HackNyang DFC desktop window (Windows). Starts the bundled backend, shows it in WebView2, and takes it down again.
// Compiled with the C# 5 compiler that is part of Windows (.NET Framework 4.x): no SDK is needed to build it.
//
// Process ownership: the backend's stdin is a pipe held by this process. When the window closes, crashes or is killed,
// the pipe closes and the backend stops by itself; the backend in turn keeps its engines in a kill-on-close job object.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// csc does not add this by itself, and without it .NET runs the window in its pre-4.7 mode: blurred on scaled displays
[assembly: TargetFramework(".NETFramework,Version=v4.8", FrameworkDisplayName = ".NET Framework 4.8")]
[assembly: AssemblyTitle("HackNyang DFC")]
[assembly: AssemblyProduct("HackNyang DFC")]
[assembly: AssemblyCompany("HackNyang")]
[assembly: AssemblyDescription("Data Recovery & Digital Forensics Center (Windows)")]
[assembly: AssemblyVersion("0.7.0.0")]
[assembly: AssemblyInformationalVersion("DFC 루페 0.7.0 (Windows)")]

static class Program
{
    public static readonly string Home = AppDomain.CurrentDomain.BaseDirectory;
    public static readonly string App = Path.Combine(Home, "app");
    public static readonly bool Korean = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "ko";
    public static string T(string ko, string en) { return Korean ? ko : en; }

    [STAThread]
    static int Main(string[] args)
    {
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object s, ResolveEventArgs e)
        {
            string f = Path.Combine(App, "shell", new AssemblyName(e.Name).Name + ".dll");
            return File.Exists(f) ? Assembly.LoadFrom(f) : null;
        };
        return Run(args);
    }

    // separate method: WebView2 types must not be touched before AssemblyResolve is in place
    static int Run(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool browser = Array.IndexOf(args, "--browser") >= 0;
        string id = "HackNyangDFC-" + Hash(Home.ToLowerInvariant() + "|" + Environment.GetEnvironmentVariable("DFC_DATA_DIR"));
        bool first;
        using (var show = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\" + id + "-show"))
        using (var bye = new EventWaitHandle(false, EventResetMode.ManualReset, @"Local\" + id + "-closing"))
        using (var mutex = new Mutex(true, @"Local\" + id, out first))
        {
            if (!first && bye.WaitOne(0))  // started again while the previous window is still shutting its backend down
            {
                try { first = mutex.WaitOne(15000); } catch (AbandonedMutexException) { first = true; }
            }
            if (!first) { show.Set(); return 0; }  // the running window comes to the front instead of a second copy
            bye.Reset();
            Application.Run(new MainForm(browser, show, bye));
            mutex.ReleaseMutex();
        }
        return 0;
    }

    static string Hash(string s)
    {
        using (var h = SHA256.Create())
            return BitConverter.ToString(h.ComputeHash(Encoding.UTF8.GetBytes(s))).Replace("-", "").Substring(0, 16);
    }
}

/// <summary>The bundled Python backend as a child process.</summary>
sealed class Backend
{
    public string Url, DataDir, Error, AppDir;  // Url contains this run's access key
    public bool Attached;  // another instance (for example run.ps1) owns the data folder: use it, never stop it
    public event Action Died;
    Process p, owner;
    bool stopping;

    public bool Alive { get { return p != null && !p.HasExited; } }

    public async Task<bool> Start()
    {
        Url = null; Error = null; Attached = false; stopping = false; owner = null;
        string py = Path.Combine(Program.App, "python", "python.exe");
        if (!File.Exists(py)) { Error = Program.T("프로그램 파일이 없습니다. 압축을 모두 푼 폴더에서 실행했는지 확인하세요.", "Program files are missing. Extract the whole ZIP first.") + "\n" + py; return false; }
        var si = new ProcessStartInfo(py, "-B -X utf8 -m dfc app --parent-pipe")
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true,
            StandardOutputEncoding = Encoding.UTF8, WorkingDirectory = Program.App
        };
        var env = si.EnvironmentVariables;
        // The bundled Python ignores PYTHON* variables and the registry (python312._pth); -B keeps the folder as shipped.
        env["DFC_APP_DIR"] = Program.Home.TrimEnd('\\');
        try { p = Process.Start(si); }
        catch (Exception x) { Error = x.Message; return false; }
        var mine = p;
        Task<string> line = mine.StandardOutput.ReadLineAsync();
        if (await Task.WhenAny(line, Task.Delay(60000)) != line) { Error = Program.T("분석 엔진이 60초 안에 시작되지 않았습니다.", "The backend did not start within 60 seconds."); Stop(); return false; }
        if (line.Result == null) { Error = Program.T("분석 엔진이 시작하자마자 끝났습니다.", "The backend ended right after start."); return false; }
        string ev; int pid;
        try
        {
            var m = new JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string, object>>(line.Result);
            ev = (string)m["event"];
            if (ev == "error") { Error = (string)m["message"]; return false; }
            DataDir = (string)m["data_dir"]; Url = (string)m["url"]; AppDir = (string)m["app"];
            pid = m["pid"] == null ? 0 : (int)m["pid"];
        }
        catch (Exception x)  // not our JSON line, or a field is missing
        {
            if (!(x is ArgumentException || x is InvalidOperationException || x is InvalidCastException || x is System.Collections.Generic.KeyNotFoundException)) throw;
            Error = Program.T("분석 엔진의 응답을 이해하지 못했습니다.", "Unexpected answer from the backend.") + "\n" + line.Result;
            Stop(); return false;
        }
        if (ev == "already-running")
        {
            if (Url == null) { Error = Program.T("같은 데이터 폴더를 쓰는 DFC가 이미 시작 중입니다. 잠시 뒤 다시 실행하세요.", "Another DFC using the same data folder is starting. Try again shortly."); return false; }
            Attached = true; p = null;
            try
            {
                owner = Process.GetProcessById(pid);
                owner.EnableRaisingEvents = true;
                var watched = owner;
                owner.Exited += delegate { if (watched == owner && !stopping && Died != null) Died(); };
            }
            catch (ArgumentException) { Error = Program.T("이미 실행 중이던 DFC가 방금 끝났습니다. 다시 시도하세요.", "The DFC that was running has just ended. Try again."); return false; }
            catch (InvalidOperationException) { }
            catch (System.ComponentModel.Win32Exception) { }  // cannot be watched: the page then reports the lost connection itself
            return true;
        }
        mine.EnableRaisingEvents = true;
        mine.Exited += delegate { if (!stopping && Died != null) Died(); };
        if (mine.HasExited && !stopping && Died != null) Died();
        return true;
    }

    public void Stop()
    {
        stopping = true;
        if (p == null) return;
        try
        {
            p.StandardInput.Close();
            if (!p.WaitForExit(10000)) p.Kill();
        }
        catch (InvalidOperationException) { }
        catch (IOException) { }
        p = null;
    }

    /// <summary>Number of queued or running jobs, -1 when it cannot be read.</summary>
    public int RunningJobs()
    {
        try
        {
            var u = new Uri(Url);
            var r = (HttpWebRequest)WebRequest.Create(new Uri(u, "/api/jobs/active"));
            r.Proxy = null; r.Timeout = 3000;
            r.Headers["Cookie"] = "dfc_" + u.Port + "=" + u.Query.Substring("?key=".Length);
            using (var a = r.GetResponse())
            using (var s = new StreamReader(a.GetResponseStream(), Encoding.UTF8))
                return int.Parse(Regex.Match(s.ReadToEnd(), "\"active\":\\s*(\\d+)").Groups[1].Value);
        }
        catch (Exception) { return -1; }
    }
}

sealed class MainForm : Form
{
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int attr, ref int value, int size);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);

    readonly Backend backend = new Backend();
    readonly bool useBrowser;
    readonly EventWaitHandle bye;
    readonly Label status = new Label();
    readonly PictureBox logo = new PictureBox();
    readonly FlowLayoutPanel buttons = new FlowLayoutPanel();
    WebView2 web;
    CoreWebView2Environment webEnv;
    bool closing;

    public MainForm(bool browser, EventWaitHandle show, EventWaitHandle closingNow)
    {
        bye = closingNow;
        useBrowser = browser;
        Text = "HackNyang DFC";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor = Color.FromArgb(15, 23, 32);
        ForeColor = Color.FromArgb(226, 232, 238);
        AutoScaleMode = AutoScaleMode.Dpi;
        Font = new Font("Malgun Gothic", 10f);
        float k = DeviceDpi / 96f;
        Rectangle wa = Screen.PrimaryScreen.WorkingArea;
        Size = new Size(Math.Min(wa.Width, (int)(1440 * k)), Math.Min(wa.Height, (int)(900 * k)));
        MinimumSize = new Size(Math.Min(wa.Width, (int)(900 * k)), Math.Min(wa.Height, (int)(600 * k)));
        StartPosition = FormStartPosition.CenterScreen;
        logo.SizeMode = PictureBoxSizeMode.Zoom;
        logo.Image = new Icon(Icon, 256, 256).ToBitmap();
        status.TextAlign = ContentAlignment.TopCenter;
        status.UseMnemonic = false;
        buttons.AutoSize = true; buttons.WrapContents = false; buttons.BackColor = BackColor;
        Controls.Add(logo); Controls.Add(status); Controls.Add(buttons);
        Resize += delegate { Center(); Spare(); };
        Say(Program.T("루페가 준비하고 있어요…", "Loupe is getting ready…"));
        backend.Died += delegate { try { BeginInvoke((Action)Crashed); } catch (InvalidOperationException) { } };
        Shown += async delegate { await Boot(); };
        var t = new Thread(delegate()
        {
            try { while (show.WaitOne()) BeginInvoke((Action)Front); }
            catch (Exception) { }  // window gone
        }) { IsBackground = true };
        HandleCreated += delegate { int on = 1; DwmSetWindowAttribute(Handle, 20, ref on, 4); };
        Load += delegate { t.Start(); };
    }

    void Center()
    {
        float k = DeviceDpi / 96f;
        int w = ClientSize.Width, h = ClientSize.Height, s = (int)(112 * k), top = Math.Max(0, h / 2 - (int)(150 * k));
        logo.SetBounds((w - s) / 2, top, s, s);
        status.SetBounds((int)(24 * k), top + s + (int)(16 * k), w - (int)(48 * k), (int)(150 * k));
        buttons.Location = new Point((w - buttons.Width) / 2, status.Bottom);
    }

    /// <summary>While the window is minimized the page keeps running, jobs too, but the browser may hand back its memory.</summary>
    void Spare()
    {
        if (web == null) return;
        try
        {
            if (web.CoreWebView2 == null) return;
            var want = WindowState == FormWindowState.Minimized ? CoreWebView2MemoryUsageTargetLevel.Low : CoreWebView2MemoryUsageTargetLevel.Normal;
            if (web.CoreWebView2.MemoryUsageTargetLevel != want) web.CoreWebView2.MemoryUsageTargetLevel = want;
        }
        catch (NotImplementedException) { }  // a WebView2 runtime from before this setting
        catch (InvalidOperationException) { }  // the browser has just gone; Boot starts another
        catch (COMException) { }
    }

    void Say(string text, params Button[] bs)
    {
        if (web != null) web.Visible = false;
        logo.Visible = status.Visible = true;
        status.Text = text;
        buttons.Controls.Clear();
        buttons.Controls.AddRange(bs);
        buttons.Visible = bs.Length > 0;
        Center();
    }

    Button Btn(string text, Action a)
    {
        var b = new Button { Text = text, AutoSize = true, FlatStyle = FlatStyle.Flat, Padding = new Padding(10, 4, 10, 4), Margin = new Padding(6) };
        b.Click += delegate { a(); };
        return b;
    }

    void Front()
    {
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        Show(); Activate(); SetForegroundWindow(Handle);
    }

    async Task Boot()
    {
        Say(Program.T("루페가 준비하고 있어요…", "Loupe is getting ready…"));
        if (!await backend.Start())
        {
            Say(Program.T("시작하지 못했습니다.", "DFC could not start.") + "\n\n" + backend.Error,
                Btn(Program.T("다시 시도", "Try again"), async delegate { await Boot(); }), Btn(Program.T("닫기", "Close"), Close));
            return;
        }
        if (closing) return;
        if (backend.Attached && !string.Equals(backend.AppDir, Program.App, StringComparison.OrdinalIgnoreCase))
        {
            Say(Program.T("다른 폴더의 DFC가 같은 데이터로 이미 실행 중입니다.\n이 프로그램을 쓰려면 먼저 그쪽을 종료하고 다시 시도하세요.", "A DFC in another folder is already running with the same data.\nTo use this copy, close the other one first and try again.") + "\n\n" + backend.AppDir,
                Btn(Program.T("다시 시도", "Try again"), async delegate { await Boot(); }),
                Btn(Program.T("실행 중인 DFC 화면 열기", "Show the running one"), async delegate { await Open(); }), Btn(Program.T("닫기", "Close"), Close));
            return;
        }
        await Open();
    }

    async Task Open()
    {
        if (!useBrowser && await OpenWeb()) return;
        // no WebView2 runtime (or --browser): the default browser shows the UI, this window keeps owning the backend
        OpenExternal(backend.Url);
        Say(Program.T("기본 브라우저에서 DFC를 열었습니다.\n이 창을 닫으면 DFC가 종료됩니다.", "DFC is open in your default browser.\nClosing this window stops DFC."),
            Btn(Program.T("브라우저에서 다시 열기", "Open in browser again"), delegate { OpenExternal(backend.Url); }), Btn(Program.T("종료", "Quit"), Close));
    }

    async Task<bool> OpenWeb()
    {
        try
        {
            if (webEnv == null)
            {
                CoreWebView2Environment.SetLoaderDllFolderPath(Path.Combine(Program.App, "shell"));
                CoreWebView2Environment.GetAvailableBrowserVersionString();
                // crash dumps would hold case data: keep them on this PC
                var o = new CoreWebView2EnvironmentOptions { IsCustomCrashReportingEnabled = true };
                webEnv = await CoreWebView2Environment.CreateAsync(null, Path.Combine(backend.DataDir, "webview"), o);
            }
            if (web == null)
            {
                web = new WebView2 { Dock = DockStyle.Fill, Visible = false, DefaultBackgroundColor = BackColor, AllowExternalDrop = false };
                Controls.Add(web);
                await web.EnsureCoreWebView2Async(webEnv);
                Setup(web.CoreWebView2);
                web.CoreWebView2.NavigationCompleted += delegate(object s, CoreWebView2NavigationCompletedEventArgs e)
                {
                    if (web == null) return;
                    if (!e.IsSuccess)
                    {
                        // a cancelled navigation is a download or a link for the browser; only a first page that never came matters
                        if (!web.Visible && !closing && e.WebErrorStatus != CoreWebView2WebErrorStatus.OperationCanceled)
                            Say(Program.T("화면을 불러오지 못했습니다.", "The page could not be loaded.") + " (" + e.WebErrorStatus + ")",
                                Btn(Program.T("다시 시도", "Try again"), delegate { web.CoreWebView2.Navigate(backend.Url); }), Btn(Program.T("닫기", "Close"), Close));
                        return;
                    }
                    logo.Visible = status.Visible = buttons.Visible = false;
                    web.Visible = true; web.BringToFront(); web.Focus();
                };
                web.CoreWebView2.ProcessFailed += delegate(object s, CoreWebView2ProcessFailedEventArgs e)
                {
                    if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) web.CoreWebView2.Reload();
                };
            }
            web.CoreWebView2.Navigate(backend.Url);
            return true;
        }
        catch (WebView2RuntimeNotFoundException) { }
        catch (DllNotFoundException) { }
        catch (FileNotFoundException) { }
        catch (COMException) { }
        if (web != null) { Controls.Remove(web); web.Dispose(); web = null; }
        return false;
    }

    bool Ours(string uri)
    {
        Uri a, b;
        return backend.Url != null && Uri.TryCreate(uri, UriKind.Absolute, out a) && Uri.TryCreate(backend.Url, UriKind.Absolute, out b)
            && a.Scheme == b.Scheme && a.Host == b.Host && a.Port == b.Port;
    }

    /// <summary>Only the local DFC pages may be shown here; everything else goes to the user's own browser.</summary>
    void Setup(CoreWebView2 c)
    {
        c.Settings.AreDevToolsEnabled = false;
        c.Settings.AreHostObjectsAllowed = false;
        c.Settings.IsPasswordAutosaveEnabled = false;
        c.Settings.IsGeneralAutofillEnabled = false;
        c.Settings.IsStatusBarEnabled = false;
        c.Settings.IsSwipeNavigationEnabled = false;
        c.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs e)
        {
            if (Ours(e.Uri) || e.Uri == "about:blank") return;
            e.Cancel = true;
            if (e.IsUserInitiated) OpenExternal(e.Uri);
        };
        c.PermissionRequested += delegate(object s, CoreWebView2PermissionRequestedEventArgs e)
        {
            e.State = e.PermissionKind == CoreWebView2PermissionKind.ClipboardRead ? CoreWebView2PermissionState.Default : CoreWebView2PermissionState.Deny;
        };
        c.NewWindowRequested += async delegate(object s, CoreWebView2NewWindowRequestedEventArgs e)
        {
            if (!Ours(e.Uri)) { e.Handled = true; if (e.IsUserInitiated) OpenExternal(e.Uri); return; }
            var d = e.GetDeferral();
            try  // report preview and similar pages get a plain window of their own
            {
                var f = new Form { Text = "HackNyang DFC", Icon = Icon, Size = new Size(Width * 3 / 4, Height * 9 / 10), StartPosition = FormStartPosition.CenterParent };
                var w = new WebView2 { Dock = DockStyle.Fill };
                f.Controls.Add(w); f.Show(this);
                await w.EnsureCoreWebView2Async(webEnv);
                Setup(w.CoreWebView2);
                w.CoreWebView2.DocumentTitleChanged += delegate { f.Text = w.CoreWebView2.DocumentTitle; };
                w.CoreWebView2.WindowCloseRequested += delegate { f.Close(); };
                w.CoreWebView2.DownloadStarting += delegate { if (w.Source == null || w.Source.ToString() == "about:blank") f.BeginInvoke((Action)f.Close); };
                e.NewWindow = w.CoreWebView2;
                e.Handled = true;
            }
            finally { d.Complete(); }
        };
        c.WebMessageReceived += delegate(object s, CoreWebView2WebMessageReceivedEventArgs e)
        {
            if (Ours(e.Source) && e.WebMessageAsJson == "{\"type\":\"pick-file\"}") BeginInvoke((Action)delegate { Pick(c); });
        };
    }

    void Pick(CoreWebView2 c)
    {
        using (var d = new OpenFileDialog())
        {
            d.Title = Program.T("증거 파일 선택 (읽기 전용으로 엽니다)", "Choose an evidence file (opened read-only)");
            d.Filter = Program.T("증거 파일", "Evidence files") + "|*.dd;*.img;*.raw;*.bin;*.001;*.e01;*.ex01;*.pcap;*.pcapng;*.mem;*.vmem;*.dmp;*.lime;*.evtx;*.lnk;*.pf;*.dat;*.hve;*.sqlite;*.db;*.journal|" + Program.T("모든 파일", "All files") + "|*.*";
            d.CheckFileExists = true; d.DereferenceLinks = false; d.RestoreDirectory = true;
            string path = d.ShowDialog(this) == DialogResult.OK ? d.FileName : null;
            c.PostWebMessageAsJson(new JavaScriptSerializer().Serialize(new { type = "picked", path = path }));
        }
    }

    static void OpenExternal(string url)
    {
        Uri u;
        if (!Uri.TryCreate(url, UriKind.Absolute, out u) || (u.Scheme != "http" && u.Scheme != "https")) return;
        try { Process.Start(new ProcessStartInfo(u.AbsoluteUri) { UseShellExecute = true }); } catch (System.ComponentModel.Win32Exception) { }
    }

    void Crashed()
    {
        if (closing) return;
        Say(Program.T("분석 엔진이 예기치 않게 끝났습니다.\n진행 중이던 작업은 '중단됨'으로 남아 있어 다시 시작한 뒤 이어서 할 수 있습니다.",
                      "The backend ended unexpectedly.\nRunning jobs are kept as 'interrupted' and can be resumed after a restart.") + "\n\n" + Path.Combine(backend.DataDir ?? "", "logs", "dfc.log"),
            Btn(Program.T("다시 시작", "Restart"), async delegate { await Boot(); }), Btn(Program.T("닫기", "Close"), Close));
    }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        base.OnFormClosing(e);
        if (e.Cancel) return;
        if (e.CloseReason == CloseReason.UserClosing && backend.Alive && backend.Url != null)
        {
            int n = backend.RunningJobs();
            if (n != 0 && MessageBox.Show(this, n < 0
                ? Program.T("진행 중인 작업이 있는지 확인하지 못했습니다. 종료하면 진행 중이던 작업은 중단됩니다.\n\n종료할까요?", "Could not check for running jobs. Quitting stops any that are running.\n\nQuit?")
                : Program.T("진행 중인 작업이 " + n + "개 있습니다. 종료하면 작업이 중단됩니다. 다시 실행하면 작업 목록에서 이어서 할 수 있습니다.\n\n종료할까요?",
                    n + " job(s) are still running. Quitting stops them; they can be resumed from the job list next time.\n\nQuit?"),
                    Text, MessageBoxButtons.OKCancel, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.OK) { e.Cancel = true; return; }
        }
        closing = true;
        bye.Set();
        Hide();
        if (web != null) { web.Dispose(); web = null; }
        backend.Stop();
    }
}
