using System.Diagnostics;
using System.Reflection;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace GingaForceRussianSetup;

internal record PatchFile(string Name, string OriginalHash, string TargetHash);

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        ApplicationConfiguration.Initialize();
        Application.Run(new InstallerForm());
    }
}

internal sealed class InstallerForm : Form
{
    private const string BackupPrefix = "_RussianTranslationBackup_";
    private readonly PatchFile[] files =
    {
        new("data.sfa", "89EB54C8C9BE16B339A12877B138A89B34B61EA9B3A85DA94564C3B451724B1C", "B46EEA71DADA4147BA8B94F38AD517F3048EF3A480DE889CBC3631EB7444C3F1"),
        new("common.sfa", "933EF52FA60DE241151804D97B82E25E6EE6F1B427F099B796AAB837940F8EB7", "39D0BB2857E6AFEE4654E1FEC0CBB740DD83B4EA508F95A38AFD32BDA7FBB70D"),
	        new("J4Credits.sfa", "3D148DB01113276E2D574668E8787FB3F29D65C64E53BCD111164FEEB0D42798", "1740A0D53AC052120C7EC01EA8CCC3F109EC17A579CA11B7D235CBE4E359FC53"),
        new("J4EndingMonologue.sfa", "E55CECE5D64B6477E6FFD6453CFD754F2D64AF80B6372B1EAF47EBA20E3C4806", "C689699DBBA340A6020FC3FD868C17631EA72FC4DE8095AC3380BEF820CA4578"),
        new("J4Opening.sfa", "4DD46CD09ABB853DFD8FF5B6041F36FA818C2DF98A2AC58DE6DA040ABFA6BE4A", "DB9E0C2C4862C525E8B53B874264E6FDAB9EA7CC1F0AD3E58B9990B67963CF86"),
        new("stage_b.sfa", "519EFDC73F202F9986A5F29893E045BBF89EE09DD9E0B2F99C1D3275B4B19BD9", "C9AB8DC220514D5A294B6322F423692023827507624D8D9337DFF236A65E9285")
    };

    private readonly TextBox pathBox = new() { Dock = DockStyle.Fill };
    private readonly Button installButton = new() { Text = "Установить", AutoSize = true };
    private readonly Button restoreButton = new() { Text = "Восстановить копию", AutoSize = true };
    private readonly Label status = new() { AutoSize = true, Text = "Укажите папку игры Ginga Force." };

    public InstallerForm()
    {
        Text = "Ginga Force — русский перевод";
        ClientSize = new Size(680, 220);
        MinimumSize = new Size(620, 250);
        Font = new Font("Segoe UI", 10);
        StartPosition = FormStartPosition.CenterScreen;

        var browse = new Button { Text = "Обзор...", AutoSize = true };
        browse.Click += (_, _) => Browse();
        installButton.Click += async (_, _) => await RunInstall();
        restoreButton.Click += (_, _) => RestoreLatest();

        var pathRow = new TableLayoutPanel { Dock = DockStyle.Top, AutoSize = true, ColumnCount = 2, Padding = new Padding(12) };
        pathRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        pathRow.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        pathRow.Controls.Add(pathBox, 0, 0);
        pathRow.Controls.Add(browse, 1, 0);

        var buttons = new FlowLayoutPanel { Dock = DockStyle.Bottom, AutoSize = true, FlowDirection = FlowDirection.RightToLeft, Padding = new Padding(12) };
        buttons.Controls.Add(installButton);
        buttons.Controls.Add(restoreButton);

        var info = new Label
        {
            Dock = DockStyle.Fill,
            Padding = new Padding(12, 4, 12, 4),
            Text = "Тестовая версия русского перевода TheLoopTeam.\nПеред установкой архивы игры будут сохранены в отдельную резервную папку."
        };
        var statusPanel = new Panel { Dock = DockStyle.Bottom, Height = 44, Padding = new Padding(12, 8, 12, 4) };
        statusPanel.Controls.Add(status);
        Controls.Add(info);
        Controls.Add(statusPanel);
        Controls.Add(buttons);
        Controls.Add(pathRow);

        pathBox.Text = FindGame() ?? @"C:\Program Files (x86)\Steam\steamapps\common\GingaForce";
    }

    private bool IsGameFolder(string path) => File.Exists(Path.Combine(path, "GingaForce_x64_Release.exe")) && files.All(f => File.Exists(Path.Combine(path, f.Name)));

    private string? FindGame()
    {
        var roots = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var keyName in new[] { @"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Valve\Steam", @"HKEY_LOCAL_MACHINE\SOFTWARE\Valve\Steam", @"HKEY_CURRENT_USER\Software\Valve\Steam" })
        {
            if (Registry.GetValue(keyName, "InstallPath", null) is string p) roots.Add(p);
            if (Registry.GetValue(keyName, "SteamPath", null) is string q) roots.Add(q.Replace('/', '\\'));
        }
        foreach (var root in roots.ToArray())
        {
            var vdf = Path.Combine(root, "steamapps", "libraryfolders.vdf");
            if (!File.Exists(vdf)) continue;
            foreach (Match m in Regex.Matches(File.ReadAllText(vdf), "\"path\"\\s+\"([^\"]+)\"")) roots.Add(m.Groups[1].Value.Replace("\\\\", "\\"));
        }
        return roots.Select(r => Path.Combine(r, "steamapps", "common", "GingaForce")).FirstOrDefault(IsGameFolder);
    }

    private void Browse()
    {
        using var dialog = new FolderBrowserDialog { Description = "Папка GingaForce", SelectedPath = pathBox.Text, ShowNewFolderButton = false };
        if (dialog.ShowDialog(this) == DialogResult.OK) pathBox.Text = dialog.SelectedPath;
    }

    private void SetBusy(bool busy, string message)
    {
        installButton.Enabled = restoreButton.Enabled = !busy;
        status.Text = message;
        UseWaitCursor = busy;
    }

    private async Task RunInstall()
    {
        var game = pathBox.Text.Trim();
        if (!IsGameFolder(game)) { MessageBox.Show(this, "В выбранной папке не найдены файлы Ginga Force.", "Неверная папка", MessageBoxButtons.OK, MessageBoxIcon.Warning); return; }
        if (Process.GetProcessesByName("GingaForce_x64_Release").Length != 0) { MessageBox.Show(this, "Закройте игру перед установкой.", "Игра запущена", MessageBoxButtons.OK, MessageBoxIcon.Warning); return; }
        SetBusy(true, "Проверяю файлы...");
        try { await Task.Run(() => Install(game)); SetBusy(false, "Перевод установлен."); MessageBox.Show(this, "Русский перевод установлен успешно.", "Готово", MessageBoxButtons.OK, MessageBoxIcon.Information); }
        catch (Exception ex) { SetBusy(false, "Установка отменена."); MessageBox.Show(this, ex.Message, "Не удалось установить", MessageBoxButtons.OK, MessageBoxIcon.Error); }
    }

    private void Install(string game)
    {
        var states = files.ToDictionary(f => f.Name, f => Hash(Path.Combine(game, f.Name)));
        var unknown = files.Where(f => states[f.Name] != f.OriginalHash && states[f.Name] != f.TargetHash).Select(f => f.Name).ToArray();
        if (unknown.Length != 0) throw new InvalidOperationException("Эти файлы отличаются и от заводских, и от текущей версии перевода:\n\n" + string.Join("\n", unknown) + "\n\nВосстановите файлы игры через Steam и повторите установку.");
        if (files.All(f => states[f.Name] == f.TargetHash)) return;

        var backup = Path.Combine(game, BackupPrefix + DateTime.Now.ToString("yyyyMMdd-HHmmss"));
        Directory.CreateDirectory(backup);
        foreach (var f in files) File.Copy(Path.Combine(game, f.Name), Path.Combine(backup, f.Name), true);

        var temp = Path.Combine(Path.GetTempPath(), "GingaForceRus_" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(temp);
        var replaced = new List<PatchFile>();
        try
        {
            var xdelta = Extract("payload.xdelta3.exe", Path.Combine(temp, "xdelta3.exe"));
            foreach (var f in files.Where(f => states[f.Name] != f.TargetHash))
            {
                var patch = Extract("payload." + f.Name + ".xdelta", Path.Combine(temp, f.Name + ".xdelta"));
                var output = Path.Combine(temp, f.Name);
                RunXdelta(xdelta, Path.Combine(game, f.Name), patch, output);
                if (Hash(output) != f.TargetHash) throw new InvalidDataException("Контрольная сумма не совпала: " + f.Name);
                File.Copy(output, Path.Combine(game, f.Name), true);
                replaced.Add(f);
            }
        }
        catch
        {
            foreach (var f in replaced) File.Copy(Path.Combine(backup, f.Name), Path.Combine(game, f.Name), true);
            throw;
        }
        finally { try { Directory.Delete(temp, true); } catch { } }
    }

    private void RestoreLatest()
    {
        var game = pathBox.Text.Trim();
        if (!IsGameFolder(game)) { MessageBox.Show(this, "Сначала укажите папку игры.", "Неверная папка"); return; }
        if (Process.GetProcessesByName("GingaForce_x64_Release").Length != 0) { MessageBox.Show(this, "Закройте игру перед восстановлением.", "Игра запущена"); return; }
        var backup = Directory.GetDirectories(game, BackupPrefix + "*").OrderByDescending(x => x).FirstOrDefault(x => files.All(f => File.Exists(Path.Combine(x, f.Name))));
        if (backup is null) { MessageBox.Show(this, "Резервная копия установщика не найдена.", "Восстановление"); return; }
        if (MessageBox.Show(this, "Восстановить файлы из\n" + backup + "?", "Подтверждение", MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
        foreach (var f in files) File.Copy(Path.Combine(backup, f.Name), Path.Combine(game, f.Name), true);
        status.Text = "Последняя резервная копия восстановлена.";
    }

    private static string Extract(string resource, string output)
    {
        using var source = Assembly.GetExecutingAssembly().GetManifestResourceStream(resource) ?? throw new InvalidDataException("В установщике отсутствует " + resource);
        using var target = File.Create(output); source.CopyTo(target); return output;
    }

    private static void RunXdelta(string exe, string source, string patch, string output)
    {
        var p = Process.Start(new ProcessStartInfo(exe) { UseShellExecute = false, CreateNoWindow = true, Arguments = $"-d -f -s \"{source}\" \"{patch}\" \"{output}\"" })!;
        p.WaitForExit(); if (p.ExitCode != 0) throw new InvalidDataException("Не удалось применить патч к " + Path.GetFileName(source));
    }

    private static string Hash(string path) => Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path)));
}
