variable "state_bucket_prefix" {
  description = "First part of the state bucket name. The AWS account ID, read at plan time, is appended to make the name globally unique."
  type        = string
  default     = "paynudge-tfstate"

  validation {
    # The account ID adds 13 characters ("-" and 12 digits); S3 allows at most 63 in total.
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$", var.state_bucket_prefix))
    error_message = "Use 3 to 50 lowercase letters, digits or hyphens, starting and ending with a letter or digit."
  }
}
