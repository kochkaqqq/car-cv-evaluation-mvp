using CarEvaluation.Application;
using Microsoft.AspNetCore.Mvc;

namespace CarEvaluation.Web.Controllers;

[ApiController]
[Route("api/evaluations")]
public sealed class EvaluationsController(EvaluateCarPhoto evaluate) : ControllerBase
{
    [HttpPost]
    [Consumes("multipart/form-data")]
    [ProducesResponseType<EvaluationResult>(StatusCodes.Status200OK)]
    [ProducesResponseType<ProblemDetails>(StatusCodes.Status400BadRequest)]
    public async Task<ActionResult<EvaluationResult>> Create(
        IFormFile photo, CancellationToken cancellationToken)
    {
        if (photo.Length == 0 || photo.Length > 20 * 1024 * 1024)
            return Problem(statusCode: 400, title: "Загрузите фотографию размером до 20 МиБ.");

        var extension = Path.GetExtension(photo.FileName).ToLowerInvariant();
        if (extension is not (".jpg" or ".jpeg" or ".png" or ".webp"))
            return Problem(statusCode: 400, title: "Допустимые форматы: JPEG, PNG и WebP.");

        try
        {
            await using var stream = photo.OpenReadStream();
            return Ok(await evaluate.RunAsync(stream, extension, cancellationToken));
        }
        catch (InvalidDataException exception)
        {
            return Problem(statusCode: 400, title: exception.Message);
        }
    }
}
