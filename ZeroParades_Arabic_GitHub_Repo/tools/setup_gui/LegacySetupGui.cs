using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

namespace ZeroParadesLegacySetup
{
    static class Program
    {
        [DllImport("user32.dll")]
        internal static extern bool SetProcessDPIAware();

        [DllImport("kernel32.dll")]
        private static extern bool AttachConsole(int dwProcessId);

        [STAThread]
        static int Main(string[] args)
        {
            if (args != null && args.Length > 0)
            {
                if (!Console.IsOutputRedirected) AttachConsole(-1);
                return CliRunner.Run(args);
            }
            try { SetProcessDPIAware(); } catch { }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new LegacySetupForm());
            return 0;
        }
    }

    internal sealed class LegacyInfo
    {
        public bool Valid;
        public string Dir;
        public string Store;
        public bool HashMatches;
        public bool Patched;
        public bool HasBackup;
        public string StatusMessage;
    }

    internal static class LegacyHelper
    {
        public const string TargetHash = "c6c65fccead1bab446650cfa57dd7cb6";
        public const string ModFolder = "ArabicMod_Windows64";

        public static string ExtractPayload(string destRoot)
        {
            Directory.CreateDirectory(destRoot);
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("ZeroParades.legacy_payload.zip"))
            {
                if (s == null) throw new InvalidDataException("تعذّر العثور على بيانات المثبّت القديم المدمجة.");
                using (ZipArchive za = new ZipArchive(s, ZipArchiveMode.Read))
                {
                    string fullBase = Path.GetFullPath(destRoot);
                    if (!fullBase.EndsWith(Path.DirectorySeparatorChar.ToString()))
                        fullBase += Path.DirectorySeparatorChar;
                    foreach (ZipArchiveEntry entry in za.Entries)
                    {
                        string rel = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                        string dst = Path.GetFullPath(Path.Combine(destRoot, rel));
                        if (!dst.StartsWith(fullBase, StringComparison.OrdinalIgnoreCase)) continue;
                        if (entry.FullName.EndsWith("/"))
                        {
                            Directory.CreateDirectory(dst);
                        }
                        else
                        {
                            Directory.CreateDirectory(Path.GetDirectoryName(dst));
                            using (Stream src = entry.Open())
                            using (FileStream outFs = new FileStream(dst, FileMode.Create, FileAccess.Write, FileShare.None))
                            {
                                src.CopyTo(outFs);
                            }
                        }
                    }
                }
            }
            return Path.Combine(destRoot, "ZeroParades_Arabic_Installer");
        }

        public static int GetEntryCount(out long sizeBytes)
        {
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("ZeroParades.legacy_payload.zip"))
            {
                if (s == null) { sizeBytes = 0; return 0; }
                sizeBytes = s.Length;
                using (ZipArchive za = new ZipArchive(s, ZipArchiveMode.Read))
                    return za.Entries.Count;
            }
        }

        public static string ResolveGameDir(string raw)
        {
            if (string.IsNullOrWhiteSpace(raw)) return "";
            string p = raw.Trim().Trim('"');
            try
            {
                if (File.Exists(p) && string.Equals(Path.GetFileName(p), "ZeroParades.exe", StringComparison.OrdinalIgnoreCase))
                    p = Path.GetDirectoryName(p);
                if (IsValidRoot(p)) return Path.GetFullPath(p).TrimEnd('\\');
                if (Directory.Exists(p))
                {
                    foreach (string subName in new[] { "Zero Parades", "ZeroParades", "ZERO PARADES - For Dead Spies" })
                    {
                        string sub = Path.Combine(p, subName);
                        if (IsValidRoot(sub)) return Path.GetFullPath(sub).TrimEnd('\\');
                    }
                }
            }
            catch { }
            return "";
        }

        private static bool IsValidRoot(string dir)
        {
            if (string.IsNullOrEmpty(dir) || !Directory.Exists(dir)) return false;
            return File.Exists(Path.Combine(dir, "ZeroParades.exe")) &&
                   Directory.Exists(Path.Combine(dir, "ZeroParades_Data", "StreamingAssets", "aa"));
        }

        public static string AutoDetectGame()
        {
            List<string> candidates = new List<string>();
            string baseDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            candidates.Add(baseDir);
            string parent = Path.GetDirectoryName(baseDir);
            if (!string.IsNullOrEmpty(parent)) candidates.Add(parent);
            try
            {
                foreach (string rk in new[] { @"SOFTWARE\WOW6432Node\GOG.com\Games\1726016440", @"SOFTWARE\GOG.com\Games\1726016440" })
                {
                    using (Microsoft.Win32.RegistryKey k = Microsoft.Win32.Registry.LocalMachine.OpenSubKey(rk))
                    {
                        if (k != null) { object v = k.GetValue("path"); if (v != null) candidates.Add(v.ToString()); }
                    }
                }
            }
            catch { }
            List<string> steamLibs = new List<string>();
            try
            {
                using (Microsoft.Win32.RegistryKey k = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(@"Software\Valve\Steam"))
                {
                    if (k != null) { object v = k.GetValue("SteamPath"); if (v != null) steamLibs.Add(v.ToString().Replace('/', '\\')); }
                }
            }
            catch { }
            foreach (string lib in new List<string>(steamLibs))
            {
                try
                {
                    string vdf = Path.Combine(lib, "steamapps", "libraryfolders.vdf");
                    if (File.Exists(vdf))
                    {
                        foreach (Match m in Regex.Matches(File.ReadAllText(vdf), "\"path\"\\s+\"([^\"]+)\""))
                            steamLibs.Add(m.Groups[1].Value.Replace(@"\\", @"\"));
                    }
                }
                catch { }
            }
            string[] names = new[] { "ZERO PARADES - For Dead Spies", "Zero Parades", "ZERO PARADES", "ZeroParades" };
            foreach (string lib in steamLibs)
                foreach (string n in names)
                    candidates.Add(Path.Combine(lib, "steamapps", "common", n));
            foreach (DriveInfo di in DriveInfo.GetDrives())
            {
                if (di.DriveType != DriveType.Fixed) continue;
                string r = di.RootDirectory.FullName;
                foreach (string n in names)
                {
                    candidates.Add(Path.Combine(r, n));
                    candidates.Add(Path.Combine(r, "Games", n));
                    candidates.Add(Path.Combine(r, "GOG Games", n));
                    candidates.Add(Path.Combine(r, "SteamLibrary", "steamapps", "common", n));
                }
            }
            foreach (string c in candidates)
            {
                string res = ResolveGameDir(c);
                if (!string.IsNullOrEmpty(res)) return res;
            }
            return "";
        }

        public static LegacyInfo Inspect(string rawDir)
        {
            LegacyInfo info = new LegacyInfo();
            string dir = ResolveGameDir(rawDir);
            if (string.IsNullOrEmpty(dir))
            {
                info.StatusMessage = "اختر مجلد اللعبة الذي يحتوي على ZeroParades.exe";
                return info;
            }
            info.Valid = true;
            info.Dir = dir;
            string aa = Path.Combine(dir, "ZeroParades_Data", "StreamingAssets", "aa");
            if (File.Exists(Path.Combine(dir, "ZeroParades_Data", "Plugins", "x86_64", "steam_api64.dll")))
                info.Store = "Steam";
            else if (Directory.GetFiles(dir, "goggame-*.info").Length > 0 || File.Exists(Path.Combine(dir, "Galaxy64.dll")))
                info.Store = "GOG";
            else
                info.Store = "Steam/GOG";

            string hashFile = Path.Combine(aa, "catalog.hash");
            string curHash = File.Exists(hashFile) ? File.ReadAllText(hashFile).Trim() : "";
            info.HashMatches = string.Equals(curHash, TargetHash, StringComparison.OrdinalIgnoreCase);
            info.Patched = Directory.Exists(Path.Combine(aa, ModFolder));
            string bk = Path.Combine(dir, "ArabicPatch_Backup");
            info.HasBackup = File.Exists(Path.Combine(bk, "catalog.bin")) || File.Exists(Path.Combine(bk, "catalog_before_mod.bin"));

            if (info.HashMatches)
            {
                info.StatusMessage = info.Patched
                    ? "✓ نسخة قديمة متوافقة (" + info.Store + ") — المود مثبّت حاليًا (ArabicMod_Windows64)"
                    : "✓ نسخة قديمة متوافقة (" + info.Store + ") — جاهزة لتثبيت المثبّت القديم";
            }
            else
            {
                info.StatusMessage = "⚠ تم اكتشاف اللعبة (" + info.Store + ") لكن بصمة الإصدار مختلفة (" + (string.IsNullOrEmpty(curHash) ? "غير معروفة" : curHash.Substring(0, Math.Min(10, curHash.Length))) + "…) — هذا المثبّت مخصص للنسخة القديمة";
            }
            return info;
        }

        public static void RunPowerShellScript(string scriptRelPath, string extraArgs, Action<int, string> onProgress)
        {
            string workRoot = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ZeroParades_Arabic", "legacy_" + Process.GetCurrentProcess().Id);
            try
            {
                onProgress(20, "جارٍ استخراج ملفات المثبّت القديم...");
                string pkgRoot = ExtractPayload(workRoot);
                string psFile = Path.Combine(pkgRoot, scriptRelPath);
                if (!File.Exists(psFile)) throw new FileNotFoundException("ملف السكربت غير موجود: " + psFile);

                onProgress(55, "جارٍ تشغيل المثبّت القديم (ستظهر نافذة التقدّم)...");
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = "powershell.exe";
                psi.Arguments = string.Format("-NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File \"{0}\" {1}", psFile, extraArgs);
                psi.WorkingDirectory = pkgRoot;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                using (Process p = Process.Start(psi))
                {
                    p.WaitForExit();
                    if (p.ExitCode != 0)
                        throw new InvalidOperationException("انتهت العملية برمز خروج (" + p.ExitCode + "). راجع ArabicPatch_Backup\\installer_log.txt إن وُجد.");
                }
                onProgress(100, "انتهى التنفيذ.");
            }
            finally
            {
                try { if (Directory.Exists(workRoot)) Directory.Delete(workRoot, true); } catch { }
            }
        }
    }

    internal static class CliRunner
    {
        public static int Run(string[] args)
        {
            try
            {
                try { if (!Console.IsOutputRedirected) Console.OutputEncoding = Encoding.UTF8; } catch { }
                string cmd = args[0].ToLowerInvariant();
                if (cmd == "--inspect")
                {
                    long sz;
                    int cnt = LegacyHelper.GetEntryCount(out sz);
                    Console.WriteLine("ZeroParades Arabic Legacy Setup (1.1.40707)");
                    Console.WriteLine("Payload size   : " + sz + " bytes");
                    Console.WriteLine("ZIP entries    : " + cnt);
                    return 0;
                }
                if (cmd == "--test")
                {
                    string target = args.Length > 1 ? args[1] : LegacyHelper.AutoDetectGame();
                    LegacyInfo li = LegacyHelper.Inspect(target);
                    Console.WriteLine("Valid   : " + li.Valid);
                    Console.WriteLine("Dir     : " + li.Dir);
                    Console.WriteLine("Store   : " + li.Store);
                    Console.WriteLine("HashOK  : " + li.HashMatches);
                    Console.WriteLine("Patched : " + li.Patched);
                    return li.Valid ? 0 : 1;
                }
                if (cmd == "--screenshot")
                {
                    if (args.Length < 2) return 2;
                    string outPath = Path.GetFullPath(args[1]);
                    string parent = Path.GetDirectoryName(outPath);
                    if (!string.IsNullOrEmpty(parent) && !Directory.Exists(parent)) Directory.CreateDirectory(parent);
                    try { Program.SetProcessDPIAware(); } catch { }
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    using (LegacySetupForm f = new LegacySetupForm())
                    {
                        f.StartPosition = FormStartPosition.Manual;
                        f.Location = new Point(-32000, -32000);
                        f.ShowInTaskbar = false;
                        f.Show();
                        Application.DoEvents();
                        using (Bitmap bmp = new Bitmap(f.Width, f.Height))
                        {
                            f.DrawToBitmap(bmp, new Rectangle(0, 0, f.Width, f.Height));
                            bmp.Save(outPath, System.Drawing.Imaging.ImageFormat.Png);
                        }
                        f.Close();
                    }
                    Console.WriteLine("Screenshot saved: " + outPath);
                    return 0;
                }
                return 2;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine("ERROR: " + ex.Message);
                return 1;
            }
        }
    }

    internal sealed class LegacySetupForm : Form
    {
        private Image _bg;
        private Panel _card;
        private Label _lblTitle;
        private Label _lblSub;
        private TextBox _txtPath;
        private Button _btnBrowse;
        private Label _lblStatus;
        private ProgressBar _bar;
        private Label _lblStep;
        private Button _btnInstall;
        private Button _btnCheck;
        private Button _btnUninstall;
        private bool _busy = false;
        private LegacyInfo _cur = new LegacyInfo();

        public LegacySetupForm()
        {
            this.Text = "المثبت القديم — تعريب ZERO PARADES (بناء 1.1.40707)";
            this.ClientSize = new Size(860, 620);
            this.FormBorderStyle = FormBorderStyle.FixedDialog;
            this.MaximizeBox = false;
            this.StartPosition = FormStartPosition.CenterScreen;
            this.BackColor = Color.FromArgb(14, 15, 20);
            this.DoubleBuffered = true;
            try { this.Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location); } catch { }
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("ZeroParades.bg.jpg"))
                if (s != null) _bg = Image.FromStream(s);

            BuildControls();
            this.Shown += delegate
            {
                _txtPath.SelectionLength = 0;
                if (_btnInstall.Enabled) _btnInstall.Focus();
            };
            string detected = LegacyHelper.AutoDetectGame();
            if (!string.IsNullOrEmpty(detected)) _txtPath.Text = detected;
            RefreshStatus();
        }

        private void BuildControls()
        {
            _card = new Panel();
            _card.Location = new Point(22, 382);
            _card.Size = new Size(816, 228);
            _card.BackColor = Color.FromArgb(238, 16, 18, 24);
            _card.Paint += delegate(object sender, PaintEventArgs e)
            {
                using (Pen pen = new Pen(Color.FromArgb(150, 224, 168, 56), 1.5f))
                    e.Graphics.DrawRectangle(pen, 0, 0, _card.Width - 1, _card.Height - 1);
            };

            _lblTitle = new Label();
            _lblTitle.RightToLeft = RightToLeft.Yes;
            _lblTitle.ForeColor = Color.FromArgb(245, 199, 98);
            _lblTitle.BackColor = Color.Transparent;
            _lblTitle.Font = new Font("Segoe UI", 12.5f, FontStyle.Bold);
            _lblTitle.Text = "المثبت القديم — تعريب \u200EZERO PARADES\u200E (بناء 1.1.40707 / مجلد المود)";
            _lblTitle.Location = new Point(18, 10);
            _lblTitle.Size = new Size(780, 28);

            _lblSub = new Label();
            _lblSub.RightToLeft = RightToLeft.Yes;
            _lblSub.ForeColor = Color.FromArgb(205, 210, 220);
            _lblSub.BackColor = Color.Transparent;
            _lblSub.Font = new Font("Segoe UI", 9f);
            _lblSub.Text = "مخصص للإصدار القديم (ArabicMod_Windows64 + تصحيح دلتا) — داخل اللعبة اختر اللغة German / العربية";
            _lblSub.Location = new Point(18, 38);
            _lblSub.Size = new Size(780, 22);

            _txtPath = new TextBox();
            _txtPath.RightToLeft = RightToLeft.No;
            _txtPath.Font = new Font("Consolas", 9.75f);
            _txtPath.BackColor = Color.FromArgb(30, 34, 44);
            _txtPath.ForeColor = Color.White;
            _txtPath.BorderStyle = BorderStyle.FixedSingle;
            _txtPath.Location = new Point(136, 66);
            _txtPath.Size = new Size(662, 27);
            _txtPath.TextChanged += delegate { if (!_busy) RefreshStatus(); };

            _btnBrowse = new Button();
            _btnBrowse.RightToLeft = RightToLeft.Yes;
            _btnBrowse.Text = "استعراض…";
            _btnBrowse.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
            _btnBrowse.FlatStyle = FlatStyle.Flat;
            _btnBrowse.FlatAppearance.BorderColor = Color.FromArgb(90, 96, 112);
            _btnBrowse.BackColor = Color.FromArgb(52, 57, 70);
            _btnBrowse.ForeColor = Color.White;
            _btnBrowse.Cursor = Cursors.Hand;
            _btnBrowse.Location = new Point(18, 65);
            _btnBrowse.Size = new Size(108, 29);
            _btnBrowse.Click += delegate
            {
                using (FolderBrowserDialog fbd = new FolderBrowserDialog())
                {
                    fbd.Description = "اختر مجلد لعبة Zero Parades (الذي يحتوي على ZeroParades.exe)";
                    if (Directory.Exists(_txtPath.Text)) fbd.SelectedPath = _txtPath.Text;
                    if (fbd.ShowDialog(this) == DialogResult.OK) _txtPath.Text = fbd.SelectedPath;
                }
            };

            _lblStatus = new Label();
            _lblStatus.RightToLeft = RightToLeft.Yes;
            _lblStatus.BackColor = Color.Transparent;
            _lblStatus.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
            _lblStatus.Location = new Point(18, 99);
            _lblStatus.Size = new Size(780, 24);

            _bar = new ProgressBar();
            _bar.Location = new Point(18, 127);
            _bar.Size = new Size(780, 12);
            _bar.Minimum = 0;
            _bar.Maximum = 100;
            _bar.Visible = false;

            _lblStep = new Label();
            _lblStep.RightToLeft = RightToLeft.Yes;
            _lblStep.ForeColor = Color.FromArgb(220, 225, 235);
            _lblStep.BackColor = Color.Transparent;
            _lblStep.Font = new Font("Segoe UI", 9f);
            _lblStep.Location = new Point(18, 142);
            _lblStep.Size = new Size(780, 22);
            _lblStep.Visible = false;

            _btnInstall = new Button();
            _btnInstall.RightToLeft = RightToLeft.Yes;
            _btnInstall.Text = "تثبيت المثبت القديم";
            _btnInstall.Font = new Font("Segoe UI", 11f, FontStyle.Bold);
            _btnInstall.FlatStyle = FlatStyle.Flat;
            _btnInstall.FlatAppearance.BorderSize = 0;
            _btnInstall.BackColor = Color.FromArgb(224, 168, 56);
            _btnInstall.ForeColor = Color.FromArgb(20, 16, 8);
            _btnInstall.Cursor = Cursors.Hand;
            _btnInstall.Location = new Point(538, 172);
            _btnInstall.Size = new Size(260, 42);
            _btnInstall.Click += delegate { RunAction(@"installer\Install.ps1", string.Format("-GamePath \"{0}\"", _cur.Dir)); };

            _btnUninstall = new Button();
            _btnUninstall.RightToLeft = RightToLeft.Yes;
            _btnUninstall.Text = "إلغاء التعريب (استعادة الأصل)";
            _btnUninstall.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
            _btnUninstall.FlatStyle = FlatStyle.Flat;
            _btnUninstall.FlatAppearance.BorderColor = Color.FromArgb(170, 75, 75);
            _btnUninstall.BackColor = Color.FromArgb(46, 26, 30);
            _btnUninstall.ForeColor = Color.FromArgb(255, 195, 190);
            _btnUninstall.Cursor = Cursors.Hand;
            _btnUninstall.Location = new Point(276, 172);
            _btnUninstall.Size = new Size(250, 42);
            _btnUninstall.Click += delegate { RunAction(@"installer\Uninstall.ps1", string.Format("-GamePath \"{0}\"", _cur.Dir)); };

            _btnCheck = new Button();
            _btnCheck.RightToLeft = RightToLeft.Yes;
            _btnCheck.Text = "فحص التوافق فقط";
            _btnCheck.Font = new Font("Segoe UI", 9f);
            _btnCheck.FlatStyle = FlatStyle.Flat;
            _btnCheck.FlatAppearance.BorderColor = Color.FromArgb(90, 96, 112);
            _btnCheck.BackColor = Color.FromArgb(34, 38, 48);
            _btnCheck.ForeColor = Color.FromArgb(215, 220, 230);
            _btnCheck.Cursor = Cursors.Hand;
            _btnCheck.Location = new Point(18, 172);
            _btnCheck.Size = new Size(140, 42);
            _btnCheck.Click += delegate { RunAction(@"installer\Install.ps1", string.Format("-GamePath \"{0}\" -Check", _cur.Dir)); };

            _card.Controls.Add(_lblTitle);
            _card.Controls.Add(_lblSub);
            _card.Controls.Add(_txtPath);
            _card.Controls.Add(_btnBrowse);
            _card.Controls.Add(_lblStatus);
            _card.Controls.Add(_bar);
            _card.Controls.Add(_lblStep);
            _card.Controls.Add(_btnInstall);
            _card.Controls.Add(_btnUninstall);
            _card.Controls.Add(_btnCheck);
            this.Controls.Add(_card);
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            base.OnPaintBackground(e);
            Graphics g = e.Graphics;
            g.Clear(Color.FromArgb(14, 15, 20));
            if (_bg != null)
            {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                int heroH = (int)Math.Round(this.ClientSize.Width * ((double)_bg.Height / _bg.Width));
                g.DrawImage(_bg, new Rectangle(0, 0, this.ClientSize.Width, heroH));
                int fadeStart = Math.Max(0, heroH - 72);
                using (LinearGradientBrush br = new LinearGradientBrush(
                    new Point(0, fadeStart), new Point(0, heroH),
                    Color.FromArgb(0, 14, 15, 20), Color.FromArgb(255, 14, 15, 20)))
                {
                    g.FillRectangle(br, 0, fadeStart, this.ClientSize.Width, heroH - fadeStart);
                }
            }
        }

        private void RefreshStatus()
        {
            _cur = LegacyHelper.Inspect(_txtPath.Text);
            _lblStatus.Text = _cur.StatusMessage;
            if (_cur.Valid)
            {
                _lblStatus.ForeColor = _cur.HashMatches ? Color.FromArgb(115, 225, 145) : Color.FromArgb(245, 185, 95);
                _btnInstall.Enabled = true;
                _btnCheck.Enabled = true;
                _btnUninstall.Enabled = _cur.Patched || _cur.HasBackup;
            }
            else
            {
                _lblStatus.ForeColor = Color.FromArgb(245, 165, 95);
                _btnInstall.Enabled = false;
                _btnCheck.Enabled = false;
                _btnUninstall.Enabled = false;
            }
        }

        private void SetBusy(bool busy)
        {
            _busy = busy;
            _txtPath.Enabled = !busy;
            _btnBrowse.Enabled = !busy;
            _btnInstall.Enabled = !busy;
            _btnCheck.Enabled = !busy;
            _btnUninstall.Enabled = !busy;
            _bar.Visible = busy;
            _lblStep.Visible = busy;
            if (!busy) RefreshStatus();
        }

        private void RunAction(string relScript, string scriptArgs)
        {
            if (!_cur.Valid || _busy) return;
            SetBusy(true);
            _bar.Value = 5;
            _lblStep.Text = "جارٍ التحضير...";
            Thread t = new Thread(delegate()
            {
                try
                {
                    LegacyHelper.RunPowerShellScript(relScript, scriptArgs, delegate(int pct, string msg)
                    {
                        this.BeginInvoke((Action)delegate
                        {
                            _bar.Value = Math.Max(0, Math.Min(100, pct));
                            _lblStep.Text = msg;
                        });
                    });
                    this.BeginInvoke((Action)delegate { SetBusy(false); });
                }
                catch (Exception ex)
                {
                    this.BeginInvoke((Action)delegate
                    {
                        SetBusy(false);
                        MessageBox.Show(this, ex.Message, "تنبيه", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    });
                }
            });
            t.IsBackground = true;
            t.Start();
        }
    }
}
