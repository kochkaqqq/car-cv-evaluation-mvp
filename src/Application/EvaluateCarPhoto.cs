using CarEvaluation.Domain;

namespace CarEvaluation.Application;

public interface IPhotoFiles
{
    Task<string> SaveAsync(Stream photo, string extension, CancellationToken cancellationToken);
}

public interface IPhotoAnalyzer
{
    Task<PhotoAssessment> AnalyzeAsync(string photoPath, CancellationToken cancellationToken);
}

public sealed record EvaluationResult(string PhotoFileName, PhotoAssessment Assessment);

public sealed class EvaluateCarPhoto(IPhotoFiles files, IPhotoAnalyzer analyzer)
{
    public async Task<EvaluationResult> RunAsync(
        Stream photo, string extension, CancellationToken cancellationToken)
    {
        var path = await files.SaveAsync(photo, extension, cancellationToken);
        var assessment = await analyzer.AnalyzeAsync(path, cancellationToken);
        return new EvaluationResult(Path.GetFileName(path), assessment);
    }
}
