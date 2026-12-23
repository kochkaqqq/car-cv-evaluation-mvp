using CarEvaluation.Application;
using CarEvaluation.Infrastructure;

var builder = WebApplication.CreateBuilder(args);
var configuration = builder.Configuration;
var contentRoot = builder.Environment.ContentRootPath;

builder.Services.AddSingleton<IPhotoFiles>(new LocalPhotoFiles(
    Path.GetFullPath(configuration["PhotoPipeline:UploadsPath"] ?? "../uploads", contentRoot)));
builder.Services.AddSingleton<IPhotoAnalyzer>(new PythonPhotoAnalyzer(
    configuration["PhotoPipeline:PythonExecutable"] ?? "python",
    Path.Combine(AppContext.BaseDirectory, "analyze_photo.py"),
    Path.GetFullPath(configuration["PhotoPipeline:ModelsPath"] ?? "../../models", contentRoot)));
builder.Services.AddScoped<EvaluateCarPhoto>();
builder.Services.AddControllers();
builder.Services.AddSwaggerGen();
builder.Services.AddProblemDetails();

var app = builder.Build();
app.UseExceptionHandler();
app.UseDefaultFiles();
app.UseStaticFiles();
app.UseSwagger();
app.UseSwaggerUI();
app.MapControllers();
app.Run();
