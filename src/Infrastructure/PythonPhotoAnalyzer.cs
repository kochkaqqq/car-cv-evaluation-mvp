using System.Diagnostics;
using System.Text;
using System.Text.Json;
using CarEvaluation.Application;
using CarEvaluation.Domain;

namespace CarEvaluation.Infrastructure;

public sealed class PythonPhotoAnalyzer(string python, string script, string models) : IPhotoAnalyzer
{
    private static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web);

    public async Task<PhotoAssessment> AnalyzeAsync(string photoPath, CancellationToken cancellationToken)
    {
        cancellationToken.ThrowIfCancellationRequested();
        var startInfo = new ProcessStartInfo(python)
        {
            WorkingDirectory = Path.GetDirectoryName(script)!,
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
            CreateNoWindow = true
        };
        startInfo.ArgumentList.Add("-X");
        startInfo.ArgumentList.Add("utf8");
        startInfo.ArgumentList.Add(script);
        startInfo.ArgumentList.Add(photoPath);
        startInfo.ArgumentList.Add(models);

        using var process = Process.Start(startInfo)
            ?? throw new InvalidOperationException("Не удалось запустить Python.");

        var output = process.StandardOutput.ReadToEndAsync();
        var errors = process.StandardError.ReadToEndAsync();
        try
        {
            await process.WaitForExitAsync(cancellationToken);
        }
        catch (OperationCanceledException)
        {
            try
            {
                process.Kill(entireProcessTree: true);
            }
            catch (InvalidOperationException) when (process.HasExited)
            {
                // Процесс успел завершиться после отмены запроса.
            }

            await process.WaitForExitAsync();
            await Task.WhenAll(output, errors);
            throw;
        }

        var json = await output;
        var diagnostics = await errors;
        if (process.ExitCode == 3)
            throw new InvalidDataException("Файл не удалось прочитать как JPEG, PNG или WebP.");

        if (process.ExitCode != 0)
            throw new InvalidOperationException($"Python завершился с кодом {process.ExitCode}. {diagnostics}");

        return JsonSerializer.Deserialize<PhotoAssessment>(json, JsonOptions)
            ?? throw new InvalidOperationException("Python не вернул результат обработки.");
    }
}
