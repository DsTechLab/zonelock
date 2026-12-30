// VpnKillSwitch.exe - starts the app without a console window.
//   (no arguments)   Start menu: run the scheduled task (no UAC prompt); fall back to a UAC prompt
//   /host [show]     used by the task: run KillSwitch.ps1 hidden
//   /start           after an update: start without opening the control panel
//   /unlock          Emergency unlock (asks for admin)
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Principal;
using System.Windows.Forms;

[assembly: AssemblyTitle("VPN Kill Switch")]
[assembly: AssemblyProduct("VPN Kill Switch")]
[assembly: AssemblyDescription("VPN Kill Switch")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

static class Launcher {
    const string AppName = "VPN Kill Switch";
    const string TaskName = "VpnKillSwitch";

    [STAThread]
    static int Main(string[] args) {
        string cmd = args.Length > 0 ? args[0].ToLowerInvariant() : "";
        try {
            if (cmd == "/host") {
                bool show = args.Length > 1 && args[1] == "show";
                return RunScript(show ? "-Show" : "");
            }
            if (cmd == "/unlock") {
                if (!IsAdmin()) return Elevate("/unlock");
                return RunScript("-Unlock");
            }
            string mode = cmd == "/start" ? "quiet" : "show";
            if (RunTask(mode)) return 0;
            return Elevate("/host " + mode);
        } catch (Exception ex) {
            MessageBox.Show(ex.Message, AppName, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static bool IsAdmin() {
        return new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator);
    }

    static int RunScript(string extra) {
        string script = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "KillSwitch.ps1");
        if (!File.Exists(script)) throw new FileNotFoundException("KillSwitch.ps1 is missing. Please install the app again.");
        string psHome = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0");
        ProcessStartInfo si = new ProcessStartInfo(Path.Combine(psHome, "powershell.exe"));
        si.Arguments = "-NoProfile -ExecutionPolicy Bypass -STA -File \"" + script + "\" " + extra;
        si.UseShellExecute = false;
        si.CreateNoWindow = true;
        si.WorkingDirectory = Environment.SystemDirectory;
        // Only trusted module folders, because this process runs as administrator
        si.EnvironmentVariables["PSModulePath"] = Path.Combine(psHome, "Modules");
        using (Process p = Process.Start(si)) {
            p.WaitForExit();
            return p.ExitCode;
        }
    }

    static int Elevate(string arguments) {
        ProcessStartInfo si = new ProcessStartInfo(Assembly.GetExecutingAssembly().Location, arguments);
        si.UseShellExecute = true;
        si.Verb = "runas";
        try { Process.Start(si); return 0; }
        catch (Win32Exception ex) {
            if (ex.NativeErrorCode == 1223) return 2;   // the user answered No
            throw;
        }
    }

    static object Call(object target, string method, params object[] a) {
        return target.GetType().InvokeMember(method, BindingFlags.InvokeMethod, null, target, a);
    }

    static bool RunTask(string mode) {
        try {
            object svc = Activator.CreateInstance(Type.GetTypeFromProgID("Schedule.Service", true));
            Call(svc, "Connect");
            object folder = Call(svc, "GetFolder", "\\");
            object task = Call(folder, "GetTask", TaskName);
            Call(task, "Run", mode);
            return true;
        } catch { return false; }
    }
}
