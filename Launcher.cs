// Uruchamianie tego samego menu i tych samych środowisk co START_OCR_AUTO.bat.
// Kompilacja w Windows za pomocą build_exe.ps1 (.NET Framework 4.x).
using System;
using System.Diagnostics;
using System.IO;
using System.Text;

internal static class Launcher
{
    private static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;

    // Bez powłoki i interpolacji poleceń. Argument jest pełną ścieżką do pliku.
    private static string QuoteFile(string path)
    {
        if (path.IndexOf('"') >= 0 || path.EndsWith("\\") || path.EndsWith("/"))
            throw new ArgumentException("Wybierz plik PDF lub MD.");
        return "\"" + path + "\"";
    }

    private static string Find(string filename)
    {
        foreach (string entry in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))
        {
            string folder = entry.Trim().Trim('"');
            if (folder.Length < 3 || folder[1] != ':' || folder[2] != '\\') continue;
            string file = Path.Combine(folder, filename);
            if (File.Exists(file)) return file;
        }
        return null;
    }

    private static int Run(string exe, string arguments)
    {
        var info = new ProcessStartInfo(exe, arguments);
        info.UseShellExecute = false;
        info.WorkingDirectory = Root;
        info.EnvironmentVariables["OCR_START_MENU"] = "1";
        using (var process = Process.Start(info))
        {
            process.WaitForExit();
            return process.ExitCode;
        }
    }

    private static int Start(string[] args)
    {
        if (args.Length == 1 && args[0] == "--version")
        {
            Console.WriteLine("OCR-Skrypt v" + File.ReadAllText(Path.Combine(Root, "VERSION")).Trim());
            return 0;
        }
        if (args.Length > 1) throw new ArgumentException("Podaj jeden plik PDF lub MD.");
        string file = args.Length == 0 ? "" : " " + QuoteFile(Path.GetFullPath(args[0]));
        string script = Path.Combine(Root, "ocr_start.py");
        if (!File.Exists(script)) throw new FileNotFoundException("Rozpakuj cały ZIP obok OCR-Skrypt.exe.");
        string command = "-B -X utf8 " + QuoteFile(script) + " auto" + file;
        string py = Find("py.exe");
        if (py != null)
            foreach (string version in new string[] { "-3.12 ", "-3.11 " })
                if (Run(py, version + "-c \"import sys\"") == 0)
                    return Run(py, version + command);
        string python = Find("python.exe");
        if (python != null) return Run(python, command);
        throw new FileNotFoundException("Zainstaluj Python 3.12 x64 z programem py i dodaj go do PATH.");
    }

    public static int Main(string[] args)
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        int status = 1;
        try { status = Start(args); }
        catch (Exception error) { Console.Error.WriteLine(error.Message); }
        if (status != 0 && !Console.IsInputRedirected && String.IsNullOrEmpty(Environment.GetEnvironmentVariable("OCR_NO_PAUSE")))
        {
            Console.Error.WriteLine("Naciśnij Enter, aby zamknąć okno.");
            Console.ReadLine();
        }
        return status;
    }
}
