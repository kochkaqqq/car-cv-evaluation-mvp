namespace CarEvaluation.Domain;

public sealed record PhotoAssessment(
    CarDetection Car,
    IReadOnlyDictionary<string, DamageSegmentation> Segmentation,
    IReadOnlyDictionary<string, DamageClassification> Classification);

public sealed record CarDetection(
    string Model,
    bool Detected,
    double? BestConfidence,
    double? SelectedConfidence,
    int[]? CropBox);

public sealed record DamageSegmentation(
    IReadOnlyDictionary<string, int> Counts,
    IReadOnlyList<DamageInstance> Instances);

public sealed record DamageInstance(
    string Label, double Confidence, double[] BoxXyxy, double[][] MaskPolygonXy);

public sealed record DamageClassification(
    bool Heavy,
    IReadOnlyDictionary<string, double> SeverityScores,
    IReadOnlyDictionary<string, double> DamageScores,
    IReadOnlyList<string> Flags);
