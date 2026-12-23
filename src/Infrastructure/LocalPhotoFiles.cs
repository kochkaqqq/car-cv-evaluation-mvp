using CarEvaluation.Application;

namespace CarEvaluation.Infrastructure;

public sealed class LocalPhotoFiles(string directory) : IPhotoFiles
{
    public async Task<string> SaveAsync(Stream photo, string extension, CancellationToken cancellationToken)
    {
        Directory.CreateDirectory(directory);
        var path = Path.Combine(directory, $"{Guid.NewGuid():N}{extension}");

        await using var file = new FileStream(
            path, FileMode.CreateNew, FileAccess.Write, FileShare.None, 81920, useAsync: true);
        try
        {
            await photo.CopyToAsync(file, cancellationToken);
        }
        catch
        {
            await file.DisposeAsync();
            File.Delete(path);
            throw;
        }

        return path;
    }
}
