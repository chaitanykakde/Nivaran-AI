resource "aws_iam_role_policy" "intake_reverse_geocoding" {
  name = "nivaran-intake-reverse-geocoding"
  role = module.compute_ec2.iam_role_name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "geo-places:ReverseGeocode"
      Resource = "arn:aws:geo-places:${var.aws_region}::provider/default"
    }]
  })
}
