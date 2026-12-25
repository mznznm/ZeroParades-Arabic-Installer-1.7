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

namespace ZeroParadesSetup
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
                if (!Console.IsOutputRedirected)
                    AttachConsole(-1);
                return CliRunner.Run(args);
            }
            try { SetProcessDPIAware(); } catch { }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupForm());
            return 0;
        }
    }

    internal sealed class SubStream : Stream
    {
        private readonly FileStream _base;
        private readonly long _start;
        private readonly long _length;
        private long _pos;

        public SubStream(FileStream baseStream, long start, long length)
        {
            _base = baseStream;
            _start = start;
            _length = length;
            _pos = 0;
        }

        public override bool CanRead { get { return true; } }
        public override bool CanSeek { get { return true; } }
        public override bool CanWrite { get { return false; } }
        public override long Length { get { return _length; } }

        public override long Position
        {
            get { return _pos; }
            set
            {
                if (value < 0 || value > _length) throw new ArgumentOutOfRangeException("value");
                _pos = value;
            }
        }

        public override int Read(byte[] buffer, int offset, int count)
        {
            long rem = _length - _pos;
            if (rem <= 0) return 0;
            if (count > rem) count = (int)rem;
            _base.Position = _start + _pos;
            int n = _base.Read(buffer, offset, count);
            _pos += n;
            return n;
        }

        public override long Seek(long offset, SeekOrigin origin)
        {
            long target = origin == SeekOrigin.Begin ? offset : (origin == SeekOrigin.Current ? _pos + offset : _length + offset);
            if (target < 0 || target > _length) throw new IOException("Seek out of payload bounds.");
            _pos = target;
            return _pos;
        }

        public override void Flush() { }
        public override void SetLength(long value) { throw new NotSupportedException(); }
        public override void Write(byte[] buffer, int offset, int count) { throw new NotSupportedException(); }
    }

    internal sealed class PayloadMeta
    {
        public long ZipOffset;
        public long ZipSize;
        public int EntryCount;
        public string Version;
    }

    internal sealed class GameInfo
    {
        public bool Valid;
        public string Dir;
        public string Store;
        public bool Patched;
        public bool HasBackup;
        public string StatusMessage;
    }

    internal static class GameHelper
    {
        public const string DialogBundle = "g5ibkj7vdwf2g67g_assets_all_9eb206f8e0ca7a9202649e6666b53149.bundle";
        public const string FontBundle = "997bd53a567ef5d457721758bc6bcd16.bundle";
        public const long OriginalDialogSize = 29417910;
        public static readonly string[] BigBundles = new string[]
        {
            "47ab2a53d75460116058cb6d4f4cdd4c.bundle",
            "5bcde2c1e3f8e4b3908b5453239f8e12.bundle",
            "71628995d4eb9e2268e73a7b2cd65876.bundle"
        };
        public static readonly string[] SixBundles = new string[]
        {
            FontBundle,
            "ff109a53fc7ba40b5238fc7c63d0c4b7.bundle",
            "42b0e343f2cf20a88ed268c45326b99e.bundle",
            "df35f51bd79be446abfacef19d6794a3.bundle",
            "b4eaac691daffe7383c27cded60a02bc.bundle",
            "7c1b62aa1547cf298fd1304c258061af.bundle"
        };

        public static PayloadMeta ReadPayloadMeta()
        {
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("ZeroParades.payload.zip"))
            {
                if (s == null || s.Length == 0)
                    throw new InvalidDataException("المثبت لا يحتوي على حزمة التثبيت المدمجة.");
                PayloadMeta m = new PayloadMeta();
                m.ZipOffset = 0;
                m.ZipSize = s.Length;
                m.Version = "7.3";
                using (ZipArchive za = new ZipArchive(s, ZipArchiveMode.Read))
                {
                    m.EntryCount = za.Entries.Count;
                    ZipArchiveEntry ve = za.GetEntry("ZeroParades_Arabic/tools/VERSION");
                    if (ve != null)
                    {
                        using (StreamReader sr = new StreamReader(ve.Open(), Encoding.UTF8))
                            m.Version = sr.ReadToEnd().Trim();
                    }
                }
                return m;
            }
        }

        public static string ExtractPayload(string tempRoot)
        {
            Directory.CreateDirectory(tempRoot);
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("ZeroParades.payload.zip"))
            {
                if (s == null) throw new InvalidDataException("تعذّر العثور على المورد المدمج.");
                using (ZipArchive za = new ZipArchive(s, ZipArchiveMode.Read))
                {
                    string fullBase = Path.GetFullPath(tempRoot);
                    if (!fullBase.EndsWith(Path.DirectorySeparatorChar.ToString()))
                        fullBase += Path.DirectorySeparatorChar;
                    foreach (ZipArchiveEntry entry in za.Entries)
                    {
                        string rel = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                        string dst = Path.GetFullPath(Path.Combine(tempRoot, rel));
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
            return Path.Combine(tempRoot, "ZeroParades_Arabic");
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
                    string sub = Path.Combine(p, "Zero Parades");
                    if (IsValidRoot(sub)) return Path.GetFullPath(sub).TrimEnd('\\');
                    sub = Path.Combine(p, "ZeroParades");
                    if (IsValidRoot(sub)) return Path.GetFullPath(sub).TrimEnd('\\');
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
                string gp = Path.Combine(baseDir, "game_path.txt");
                if (File.Exists(gp)) candidates.Add(File.ReadAllText(gp, Encoding.UTF8).Trim());
            }
            catch { }

            string[] gameNames = new string[] { "ZERO PARADES - For Dead Spies", "Zero Parades", "ZERO PARADES", "ZeroParades" };
            List<string> steamRoots = new List<string>();
            try
            {
                object val = Microsoft.Win32.Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam", "SteamPath", null);
                if (val != null) steamRoots.Add(val.ToString().Replace('/', '\\'));
            }
            catch { }
            string pf86 = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86);
            string pf = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
            if (!string.IsNullOrEmpty(pf86)) steamRoots.Add(Path.Combine(pf86, "Steam"));
            if (!string.IsNullOrEmpty(pf)) steamRoots.Add(Path.Combine(pf, "Steam"));

            List<string> steamLibs = new List<string>();
            foreach (string sr in steamRoots)
            {
                steamLibs.Add(sr);
                try
                {
                    string vdf = Path.Combine(sr, "steamapps", "libraryfolders.vdf");
                    if (File.Exists(vdf))
                    {
                        string txt = File.ReadAllText(vdf, Encoding.UTF8);
                        foreach (Match m in Regex.Matches(txt, "\"path\"\\s+\"([^\"]+)\""))
                            steamLibs.Add(m.Groups[1].Value.Replace("\\\\", "\\"));
                    }
                }
                catch { }
            }

            foreach (string lib in steamLibs)
                foreach (string gn in gameNames)
                    candidates.Add(Path.Combine(lib, "steamapps", "common", gn));

            string[] drives = new string[] { "C:", "D:", "E:", "F:", "G:", "H:" };
            foreach (string d in drives)
            {
                foreach (string gn in gameNames)
                {
                    candidates.Add(Path.Combine(d + "\\", "SteamLibrary", "steamapps", "common", gn));
                    candidates.Add(Path.Combine(d + "\\", "Steam", "steamapps", "common", gn));
                    candidates.Add(Path.Combine(d + "\\", "GOG Games", gn));
                    candidates.Add(Path.Combine(d + "\\", "GOG Galaxy", "Games", gn));
                    candidates.Add(Path.Combine(d + "\\", "Games", gn));
                    candidates.Add(Path.Combine(d + "\\", gn));
                }
            }
            if (!string.IsNullOrEmpty(pf86))
                foreach (string gn in gameNames)
                    candidates.Add(Path.Combine(pf86, "GOG Galaxy", "Games", gn));
            if (!string.IsNullOrEmpty(pf))
                foreach (string gn in gameNames)
                    candidates.Add(Path.Combine(pf, "GOG Galaxy", "Games", gn));

            foreach (string c in candidates)
            {
                string r = ResolveGameDir(c);
                if (!string.IsNullOrEmpty(r)) return r;
            }
            return "";
        }

        public static GameInfo Inspect(string rawPath)
        {
            GameInfo info = new GameInfo();
            string dir = ResolveGameDir(rawPath);
            if (string.IsNullOrEmpty(dir))
            {
                info.Valid = false;
                info.StatusMessage = "لم يتم العثور على ZeroParades.exe ومجلد StreamingAssets في المسار المحدد.";
                return info;
            }
            string aa = Path.Combine(dir, "ZeroParades_Data", "StreamingAssets", "aa");
            string bd = Path.Combine(aa, "StandaloneWindows64");
            string dlg = Path.Combine(bd, DialogBundle);
            string fnt = Path.Combine(bd, FontBundle);
            string cat = Path.Combine(aa, "catalog.bin");
            if (!File.Exists(dlg) || !File.Exists(fnt) || !File.Exists(cat))
            {
                info.Valid = false;
                info.StatusMessage = "بعض ملفات الحزم الأساسية مفقودة داخل مجلد اللعبة.";
                return info;
            }

            info.Valid = true;
            info.Dir = dir;

            bool hasGog = Directory.GetFiles(dir, "goggame-*.info").Length > 0 || File.Exists(Path.Combine(dir, "gog.ico"));
            bool hasSteam = File.Exists(Path.Combine(dir, "ZeroParades_Data", "Plugins", "x86_64", "steam_api64.dll"));
            info.Store = hasGog ? "GOG" : (hasSteam ? "Steam" : "PC");

            string bk = Path.Combine(dir, "ArabicPatch_Backup");
            info.HasBackup = Directory.Exists(bk) &&
                             (Directory.GetFiles(bk, "*.bundle").Length > 0 || Directory.Exists(Path.Combine(bk, "before_font_port")));
            long dlgSize = new FileInfo(dlg).Length;
            info.Patched = info.HasBackup && dlgSize != OriginalDialogSize;

            if (info.Patched)
                info.StatusMessage = string.Format("✓ تم اكتشاف اللعبة (نسخة {0}) — معرَّبة حاليًا (يمكن التحديث إلى v7.3 أو استعادة الأصل)", info.Store);
            else
                info.StatusMessage = string.Format("✓ تم اكتشاف اللعبة (نسخة {0}) — متوافقة وجاهزة لتثبيت التعريب (v7.3)", info.Store);

            return info;
        }

        public static bool SpacingAlreadyApplied(string gameDir)
        {
            string bk = Path.Combine(gameDir, "ArabicPatch_Backup");
            string stPath = Path.Combine(bk, "patched_sizes.json");
            string bigMarker = Path.Combine(bk, "big_patched.txt");
            if (!File.Exists(stPath) || !File.Exists(bigMarker)) return false;
            try
            {
                string json = File.ReadAllText(stPath, Encoding.UTF8);
                string bd = Path.Combine(gameDir, "ZeroParades_Data", "StreamingAssets", "aa", "StandaloneWindows64");
                List<string> all = new List<string>();
                all.AddRange(BigBundles);
                all.AddRange(SixBundles);
                foreach (string b in all)
                {
                    Match m = Regex.Match(json, "\"" + Regex.Escape(b) + "\"\\s*:\\s*(\\d+)");
                    if (!m.Success) return false;
                    long expected = long.Parse(m.Groups[1].Value);
                    string bp = Path.Combine(bd, b);
                    if (!File.Exists(bp) || new FileInfo(bp).Length != expected) return false;
                }
                return true;
            }
            catch { return false; }
        }

        public static bool IsGameUpdateStale(string gameDir)
        {
            string aa = Path.Combine(gameDir, "ZeroParades_Data", "StreamingAssets", "aa");
            string bk = Path.Combine(gameDir, "ArabicPatch_Backup");
            string mk = Path.Combine(bk, "game_signature.txt");
            if (!Directory.Exists(bk)) return false;
            string ver = File.Exists(Path.Combine(gameDir, "version.txt")) ? File.ReadAllText(Path.Combine(gameDir, "version.txt"), Encoding.UTF8).Trim() : "";
            string ch = File.Exists(Path.Combine(aa, "catalog.hash")) ? File.ReadAllText(Path.Combine(aa, "catalog.hash"), Encoding.UTF8).Trim() : "";
            string sig = ver + "|" + ch;
            if (File.Exists(mk))
                return File.ReadAllText(mk, Encoding.UTF8).Trim() != sig;
            return false;
        }

        public static int RunPython(string pyExe, string workDir, string arguments, string stdinText, List<string> logLines)
        {
            ProcessStartInfo psi = new ProcessStartInfo();
            psi.FileName = pyExe;
            psi.Arguments = arguments;
            psi.WorkingDirectory = workDir;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardInput = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.StandardOutputEncoding = Encoding.UTF8;
            psi.StandardErrorEncoding = Encoding.UTF8;
            psi.EnvironmentVariables["PYTHONUTF8"] = "1";
            psi.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";

            using (Process p = new Process())
            {
                p.StartInfo = psi;
                StringBuilder sbOut = new StringBuilder();
                StringBuilder sbErr = new StringBuilder();
                p.OutputDataReceived += delegate(object s, DataReceivedEventArgs e)
                {
                    if (e.Data != null) lock (sbOut) sbOut.AppendLine(e.Data);
                };
                p.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e)
                {
                    if (e.Data != null) lock (sbErr) sbErr.AppendLine(e.Data);
                };
                p.Start();
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                if (!string.IsNullOrEmpty(stdinText))
                    p.StandardInput.Write(stdinText);
                p.StandardInput.Close();
                p.WaitForExit();

                lock (sbOut)
                {
                    if (sbOut.Length > 0) logLines.Add(sbOut.ToString().TrimEnd());
                }
                lock (sbErr)
                {
                    if (sbErr.Length > 0) logLines.Add("STDERR: " + sbErr.ToString().TrimEnd());
                }
                return p.ExitCode;
            }
        }

        public static string RunInstall(string gameDir, Func<bool> confirmStaleUpdate, Action<int, string> onProgress)
        {
            if (Process.GetProcessesByName("ZeroParades").Length > 0)
                throw new InvalidOperationException("اللعبة قيد التشغيل حاليًا. أغلق ZeroParades.exe ثم أعد المحاولة.");

            string tempRoot = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ZeroParades_Arabic", "work_" + Process.GetCurrentProcess().Id);
            List<string> logs = new List<string>();
            try
            {
                onProgress(5, "جارٍ استخراج ملفات المثبّت المدمجة...");
                string pkgRoot = ExtractPayload(tempRoot);
                string pyExe = Path.Combine(pkgRoot, "runtime", "python.exe");
                if (!File.Exists(pyExe))
                    throw new FileNotFoundException("تعذّر العثور على بيئة بايثون المدمجة.");

                onProgress(12, "[1/5] فحص نسخة اللعبة والمتجر (Steam / GOG)...");
                string stdinGuard = null;
                if (IsGameUpdateStale(gameDir))
                {
                    if (confirmStaleUpdate == null || !confirmStaleUpdate())
                        throw new OperationCanceledException("تم إيقاف التثبيت لأن اللعبة قد تغيّر إصدارها ولم يُؤكَّد التحقق من الملفات الأصلية.");
                    stdinGuard = "y\n";
                }
                RunPython(pyExe, pkgRoot, string.Format("tools\\store_check.py \"{0}\" --pre", gameDir), null, logs);
                int vgRc = RunPython(pyExe, pkgRoot, string.Format("tools\\version_guard.py \"{0}\"", gameDir), stdinGuard, logs);
                if (vgRc != 0) throw new InvalidOperationException("فشل فحص توافق النسخة (version_guard.py).");

                onProgress(22, "[2/5] فحص وتثبيت الخط العربي...");
                int rcFont = RunPython(pyExe, pkgRoot, string.Format("tools\\port_arabic_font.py --game \"{0}\"", gameDir), null, logs);
                if (rcFont != 0) throw new InvalidOperationException("فشل خطوة الخط العربي:\n" + TailLogs(logs));

                onProgress(38, "[3/5] بناء وحقن 73,708 سطرًا معرّبًا (قد يستغرق نحو دقيقة)...");
                int rcTr = RunPython(pyExe, pkgRoot, string.Format("tools\\rebuild_translation.py --game \"{0}\"", gameDir), null, logs);
                if (rcTr != 0) throw new InvalidOperationException("فشل بناء وحقن الترجمة:\n" + TailLogs(logs));

                string rcBig = "0";
                string rcSix = "0";
                if (SpacingAlreadyApplied(gameDir))
                {
                    logs.Add("SpacingAlreadyApplied = true: تم الإبقاء على تباعد الحزم المضبوط مسبقًا.");
                    onProgress(86, "[4/5] تباعد الحروف في الحزم مضبوط مسبقًا — تم التحقق بنجاح...");
                }
                else
                {
                    onProgress(55, "[4/5] ضبط تباعد الحروف في الحزم الثلاث الكبيرة (يستغرق قليلًا)...");
                    int bRc = RunPython(pyExe, pkgRoot, string.Format("tools\\fix_spacing_big.py --game \"{0}\"", gameDir), null, logs);
                    rcBig = bRc.ToString();
                    if (bRc != 0) throw new InvalidOperationException("فشل ضبط تباعد الحزم الكبيرة:\n" + TailLogs(logs));

                    onProgress(78, "[4/5] ضبط تباعد الحروف وجداول التنسيق في الحزم الست...");
                    string sixArg = string.Join(" ", SixBundles);
                    int sRc = RunPython(pyExe, pkgRoot, string.Format("tools\\fix_spacing_big.py --game \"{0}\" --bundles {1}", gameDir, sixArg), null, logs);
                    rcSix = sRc.ToString();
                    if (sRc != 0) throw new InvalidOperationException("فشل ضبط تباعد الحزم الست:\n" + TailLogs(logs));
                }

                onProgress(95, "[5/5] التحقق النهائي من catalog.bin وكتابة FIX_REPORT.txt...");
                RunPython(pyExe, pkgRoot, string.Format("tools\\store_check.py \"{0}\" --post", gameDir), null, logs);
                RunPython(pyExe, pkgRoot, string.Format("tools\\make_report.py \"{0}\" font={1} translation={2} spacing_big={3} spacing_bundles={4}", gameDir, rcFont, rcTr, rcBig, rcSix), null, logs);

                SaveSetupLog(gameDir, logs);
                onProgress(100, "اكتمل تثبيت التعريب بنجاح!");
                string rep = Path.Combine(gameDir, "FIX_REPORT.txt");
                return File.Exists(rep) ? File.ReadAllText(rep, Encoding.UTF8) : "تم التثبيت بنجاح.";
            }
            catch
            {
                try { SaveSetupLog(gameDir, logs); } catch { }
                throw;
            }
            finally
            {
                try { if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, true); } catch { }
            }
        }

        public static string RunUninstall(string gameDir, Action<int, string> onProgress)
        {
            if (Process.GetProcessesByName("ZeroParades").Length > 0)
                throw new InvalidOperationException("اللعبة قيد التشغيل حاليًا. أغلق ZeroParades.exe ثم أعد المحاولة.");

            string tempRoot = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ZeroParades_Arabic", "uninst_" + Process.GetCurrentProcess().Id);
            List<string> logs = new List<string>();
            try
            {
                onProgress(20, "جارٍ تجهيز أداة استعادة الملفات الأصلية...");
                string pkgRoot = ExtractPayload(tempRoot);
                string pyExe = Path.Combine(pkgRoot, "runtime", "python.exe");
                onProgress(60, "جارٍ استعادة الحزم الأصلية وcatalog.bin من ArabicPatch_Backup...");
                int rc = RunPython(pyExe, pkgRoot, string.Format("tools\\restore_original.py \"{0}\"", gameDir), null, logs);
                if (rc != 0) throw new InvalidOperationException("تعذّرت الاستعادة:\n" + TailLogs(logs));
                onProgress(100, "تمت استعادة ملفات اللعبة الأصلية بنجاح.");
                return TailLogs(logs);
            }
            finally
            {
                try { if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, true); } catch { }
            }
        }

        private static void SaveSetupLog(string gameDir, List<string> logs)
        {
            string bk = Path.Combine(gameDir, "ArabicPatch_Backup");
            if (Directory.Exists(bk))
                File.WriteAllLines(Path.Combine(bk, "setup_installer_log.txt"), logs.ToArray(), Encoding.UTF8);
        }

        private static string TailLogs(List<string> logs)
        {
            if (logs.Count == 0) return "";
            string joined = string.Join("\n", logs.ToArray());
            if (joined.Length > 700) joined = joined.Substring(joined.Length - 700);
            return joined;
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
                    PayloadMeta m = GameHelper.ReadPayloadMeta();
                    Console.WriteLine("ZeroParades Arabic Setup (Single-File GUI v" + m.Version + ")");
                    Console.WriteLine("Payload offset : " + m.ZipOffset);
                    Console.WriteLine("Payload size   : " + m.ZipSize + " bytes");
                    Console.WriteLine("ZIP entries    : " + m.EntryCount);
                    return 0;
                }
                if (cmd == "--test")
                {
                    string target = args.Length > 1 ? args[1] : GameHelper.AutoDetectGame();
                    GameInfo gi = GameHelper.Inspect(target);
                    Console.WriteLine("Valid   : " + gi.Valid);
                    Console.WriteLine("Dir     : " + gi.Dir);
                    Console.WriteLine("Store   : " + gi.Store);
                    Console.WriteLine("Patched : " + gi.Patched);
                    Console.WriteLine("Backup  : " + gi.HasBackup);
                    Console.WriteLine("Status  : " + gi.StatusMessage);
                    return gi.Valid ? 0 : 1;
                }
                if (cmd == "--silent")
                {
                    string target = args.Length > 1 ? args[1] : GameHelper.AutoDetectGame();
                    GameInfo gi = GameHelper.Inspect(target);
                    if (!gi.Valid) { Console.Error.WriteLine(gi.StatusMessage); return 1; }
                    GameHelper.RunInstall(gi.Dir, delegate { return false; }, delegate(int pct, string msg)
                    {
                        Console.WriteLine(string.Format("[{0}%] {1}", pct, msg));
                    });
                    return 0;
                }
                if (cmd == "--uninstall")
                {
                    string target = args.Length > 1 ? args[1] : GameHelper.AutoDetectGame();
                    GameInfo gi = GameHelper.Inspect(target);
                    if (!gi.Valid) { Console.Error.WriteLine(gi.StatusMessage); return 1; }
                    GameHelper.RunUninstall(gi.Dir, delegate(int pct, string msg)
                    {
                        Console.WriteLine(string.Format("[{0}%] {1}", pct, msg));
                    });
                    return 0;
                }
                if (cmd == "--screenshot")
                {
                    if (args.Length < 2)
                    {
                        Console.Error.WriteLine("Usage: --screenshot <out.png>");
                        return 2;
                    }
                    string outPath = Path.GetFullPath(args[1]);
                    string parent = Path.GetDirectoryName(outPath);
                    if (!string.IsNullOrEmpty(parent) && !Directory.Exists(parent))
                        Directory.CreateDirectory(parent);
                    try { Program.SetProcessDPIAware(); } catch { }
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    using (SetupForm f = new SetupForm())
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
                Console.Error.WriteLine("Unknown flag: " + cmd);
                return 2;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine("ERROR: " + ex.Message);
                return 1;
            }
        }
    }

    internal sealed class SetupForm : Form
    {
        private Image _bg;
        private Panel _card;
        private Label _lblTitle;
        private Label _lblSub;
        private TextBox _txtPath;
        private Button _btnBrowse;
        private Label _lblStatus;
        private Button _btnInstall;
        private Button _btnUninstall;
        private Button _btnReport;
        private ProgressBar _bar;
        private Label _lblStep;
        private string _ver = "7.3";
        private bool _busy = false;
        private GameInfo _curInfo = new GameInfo();

        public SetupForm()
        {
            this.Text = "تعريب ZERO PARADES — الإصدار 7.3";
            this.ClientSize = new Size(860, 620);
            this.FormBorderStyle = FormBorderStyle.FixedDialog;
            this.MaximizeBox = false;
            this.StartPosition = FormStartPosition.CenterScreen;
            this.BackColor = Color.FromArgb(14, 15, 20);
            this.DoubleBuffered = true;
            try { this.Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location); } catch { }

            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("ZeroParades.bg.jpg"))
            {
                if (s != null) _bg = Image.FromStream(s);
            }
            try
            {
                PayloadMeta meta = GameHelper.ReadPayloadMeta();
                if (!string.IsNullOrEmpty(meta.Version))
                {
                    _ver = meta.Version;
                    this.Text = "تعريب ZERO PARADES — الإصدار " + _ver;
                }
            }
            catch { }

            BuildControls();
            this.Shown += delegate
            {
                _txtPath.SelectionLength = 0;
                if (_btnInstall.Enabled) _btnInstall.Focus();
            };

            string detected = GameHelper.AutoDetectGame();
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
                {
                    e.Graphics.DrawRectangle(pen, 0, 0, _card.Width - 1, _card.Height - 1);
                }
            };

            _lblTitle = new Label();
            _lblTitle.RightToLeft = RightToLeft.Yes;
            _lblTitle.ForeColor = Color.FromArgb(245, 199, 98);
            _lblTitle.BackColor = Color.Transparent;
            _lblTitle.Font = new Font("Segoe UI", 12.5f, FontStyle.Bold);
            _lblTitle.Text = "تعريب \u200EZERO PARADES — For Dead Spies\u200E — الإصدار " + _ver;
            _lblTitle.Location = new Point(18, 10);
            _lblTitle.Size = new Size(780, 28);

            _lblSub = new Label();
            _lblSub.RightToLeft = RightToLeft.Yes;
            _lblSub.ForeColor = Color.FromArgb(205, 210, 220);
            _lblSub.BackColor = Color.Transparent;
            _lblSub.Font = new Font("Segoe UI", 9f, FontStyle.Regular);
            _lblSub.Text = "مثبّت مستقل بنقرة واحدة — متوافق مع نسختي Steam وGOG — داخل اللعبة اختر اللغة German / العربية";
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
            _btnBrowse.Click += delegate { BrowseFolder(); };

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
            _btnInstall.Text = "تثبيت التعريب";
            _btnInstall.Font = new Font("Segoe UI", 11f, FontStyle.Bold);
            _btnInstall.FlatStyle = FlatStyle.Flat;
            _btnInstall.FlatAppearance.BorderSize = 0;
            _btnInstall.BackColor = Color.FromArgb(224, 168, 56);
            _btnInstall.ForeColor = Color.FromArgb(20, 16, 8);
            _btnInstall.Cursor = Cursors.Hand;
            _btnInstall.Location = new Point(538, 172);
            _btnInstall.Size = new Size(260, 42);
            _btnInstall.Click += delegate { StartInstall(); };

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
            _btnUninstall.Click += delegate { StartUninstall(); };

            _btnReport = new Button();
            _btnReport.RightToLeft = RightToLeft.Yes;
            _btnReport.Text = "فتح التقرير";
            _btnReport.Font = new Font("Segoe UI", 9f);
            _btnReport.FlatStyle = FlatStyle.Flat;
            _btnReport.FlatAppearance.BorderColor = Color.FromArgb(90, 96, 112);
            _btnReport.BackColor = Color.FromArgb(34, 38, 48);
            _btnReport.ForeColor = Color.FromArgb(215, 220, 230);
            _btnReport.Cursor = Cursors.Hand;
            _btnReport.Location = new Point(18, 172);
            _btnReport.Size = new Size(120, 42);
            _btnReport.Click += delegate
            {
                if (_curInfo.Valid)
                {
                    string rp = Path.Combine(_curInfo.Dir, "FIX_REPORT.txt");
                    if (File.Exists(rp)) Process.Start("notepad.exe", "\"" + rp + "\"");
                }
            };

            _card.Controls.Add(_lblTitle);
            _card.Controls.Add(_lblSub);
            _card.Controls.Add(_txtPath);
            _card.Controls.Add(_btnBrowse);
            _card.Controls.Add(_lblStatus);
            _card.Controls.Add(_bar);
            _card.Controls.Add(_lblStep);
            _card.Controls.Add(_btnInstall);
            _card.Controls.Add(_btnUninstall);
            _card.Controls.Add(_btnReport);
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
                    new Point(0, fadeStart),
                    new Point(0, heroH),
                    Color.FromArgb(0, 14, 15, 20),
                    Color.FromArgb(255, 14, 15, 20)))
                {
                    g.FillRectangle(br, 0, fadeStart, this.ClientSize.Width, heroH - fadeStart);
                }
            }
        }

        private void BrowseFolder()
        {
            using (FolderBrowserDialog fbd = new FolderBrowserDialog())
            {
                fbd.Description = "اختر مجلد لعبة Zero Parades (الذي يحتوي على ZeroParades.exe)";
                fbd.ShowNewFolderButton = false;
                if (Directory.Exists(_txtPath.Text)) fbd.SelectedPath = _txtPath.Text;
                if (fbd.ShowDialog(this) == DialogResult.OK)
                    _txtPath.Text = fbd.SelectedPath;
            }
        }

        private void RefreshStatus()
        {
            _curInfo = GameHelper.Inspect(_txtPath.Text);
            if (_curInfo.Valid)
            {
                _lblStatus.ForeColor = Color.FromArgb(115, 232, 142);
                _lblStatus.Text = _curInfo.StatusMessage;
                _btnInstall.Text = _curInfo.Patched ? "تحديث / إعادة تثبيت التعريب" : "تثبيت التعريب";
                _btnInstall.Enabled = !_busy;
                _btnInstall.BackColor = Color.FromArgb(224, 168, 56);
                _btnUninstall.Enabled = !_busy && _curInfo.HasBackup;
                _btnReport.Visible = File.Exists(Path.Combine(_curInfo.Dir, "FIX_REPORT.txt"));
            }
            else
            {
                _lblStatus.ForeColor = Color.FromArgb(255, 132, 120);
                _lblStatus.Text = string.IsNullOrWhiteSpace(_txtPath.Text)
                    ? "اختر مجلد اللعبة الذي يحتوي على ZeroParades.exe ثم اضغط تثبيت التعريب."
                    : _curInfo.StatusMessage;
                _btnInstall.Text = "تثبيت التعريب";
                _btnInstall.Enabled = false;
                _btnInstall.BackColor = Color.FromArgb(75, 78, 88);
                _btnUninstall.Enabled = false;
                _btnReport.Visible = false;
            }
        }

        private void SetBusy(bool busy)
        {
            _busy = busy;
            _txtPath.Enabled = !busy;
            _btnBrowse.Enabled = !busy;
            _btnInstall.Visible = !busy;
            _btnUninstall.Visible = !busy;
            _btnReport.Visible = !busy && _curInfo.Valid && File.Exists(Path.Combine(_curInfo.Dir, "FIX_REPORT.txt"));
            _bar.Visible = busy;
            _lblStep.Visible = busy;
        }

        private void StartInstall()
        {
            if (!_curInfo.Valid) return;
            string dir = _curInfo.Dir;
            SetBusy(true);
            _bar.Value = 0;
            _lblStep.Text = "جارٍ التحضير...";

            Thread th = new Thread(delegate()
            {
                try
                {
                    string report = GameHelper.RunInstall(
                        dir,
                        delegate
                        {
                            bool allow = false;
                            this.Invoke((MethodInvoker)delegate
                            {
                                DialogResult dr = MessageBox.Show(this,
                                    "تنبيه: يبدو أن اللعبة حُدّثت منذ آخر تعريب.\nهل تحققت من سلامة الملفات الأصلية (Verify Integrity / Repair) وتريد المتابعة ونقل النسخة الاحتياطية القديمة جانبًا؟",
                                    "تحديث اللعبة", MessageBoxButtons.YesNo, MessageBoxIcon.Warning,
                                    MessageBoxDefaultButton.Button2, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign);
                                allow = (dr == DialogResult.Yes);
                            });
                            return allow;
                        },
                        delegate(int pct, string msg)
                        {
                            this.Invoke((MethodInvoker)delegate
                            {
                                _bar.Value = Math.Max(0, Math.Min(100, pct));
                                _lblStep.Text = msg;
                            });
                        });

                    this.Invoke((MethodInvoker)delegate
                    {
                        SetBusy(false);
                        RefreshStatus();
                        MessageBox.Show(this,
                            "تم تثبيت التعريب (v" + _ver + ") بنجاح على نسخة " + _curInfo.Store + "!\n\nافتح اللعبة واختر اللغة العربية / الألمانية (German) من الإعدادات.\nالتقرير محفوظ في FIX_REPORT.txt.",
                            "اكتمل التثبيت", MessageBoxButtons.OK, MessageBoxIcon.Information,
                            MessageBoxDefaultButton.Button1, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign);
                    });
                }
                catch (OperationCanceledException ex)
                {
                    this.Invoke((MethodInvoker)delegate
                    {
                        SetBusy(false);
                        RefreshStatus();
                        MessageBox.Show(this, ex.Message, "تم الإلغاء", MessageBoxButtons.OK, MessageBoxIcon.Information,
                            MessageBoxDefaultButton.Button1, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign);
                    });
                }
                catch (Exception ex)
                {
                    this.Invoke((MethodInvoker)delegate
                    {
                        SetBusy(false);
                        RefreshStatus();
                        MessageBox.Show(this,
                            "حدث خطأ أثناء التثبيت ولم يُتلف أي ملف أساسي.\n\n" + ex.Message,
                            "تعذّر التثبيت", MessageBoxButtons.OK, MessageBoxIcon.Error,
                            MessageBoxDefaultButton.Button1, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign);
                    });
                }
            });
            th.IsBackground = true;
            th.Start();
        }

        private void StartUninstall()
        {
            if (!_curInfo.Valid || !_curInfo.HasBackup) return;
            DialogResult ok = MessageBox.Show(this,
                "سيتم إلغاء التعريب واستعادة ملفات اللعبة الأصلية في:\n" + _curInfo.Dir + "\n\nهل تريد المتابعة؟",
                "تأكيد الاستعادة", MessageBoxButtons.YesNo, MessageBoxIcon.Question,
                MessageBoxDefaultButton.Button2, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign);
            if (ok != DialogResult.Yes) return;

            string dir = _curInfo.Dir;
            SetBusy(true);
            _bar.Value = 0;
            _lblStep.Text = "جارٍ استعادة الملفات الأصلية...";

            Thread th = new Thread(delegate()
            {
                try
                {
                    GameHelper.RunUninstall(dir, delegate(int pct, string msg)
                    {
                        this.Invoke((MethodInvoker)delegate
                        {
                            _bar.Value = Math.Max(0, Math.Min(100, pct));
                            _lblStep.Text = msg;
                        });
                    });
                    this.Invoke((MethodInvoker)delegate
                    {
                        SetBusy(false);
                        RefreshStatus();
                        MessageBox.Show(this,
                            "تمت استعادة ملفات اللعبة الأصلية بنجاح.",
                            "تمت الاستعادة", MessageBoxButtons.OK, MessageBoxIcon.Information,
                            MessageBoxDefaultButton.Button1, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign);
                    });
                }
                catch (Exception ex)
                {
                    this.Invoke((MethodInvoker)delegate
                    {
                        SetBusy(false);
                        RefreshStatus();
                        MessageBox.Show(this,
                            "حدث خطأ أثناء الاستعادة:\n" + ex.Message,
                            "خطأ", MessageBoxButtons.OK, MessageBoxIcon.Error,
                            MessageBoxDefaultButton.Button1, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign);
                    });
                }
            });
            th.IsBackground = true;
            th.Start();
        }
    }
}
