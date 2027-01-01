variable "NATIVE_BY_DIGEST" { default = "false" }
variable "TAG" { default = "dev" }
variable "REGISTRY" { default = "ghcr.io/resana-ai/kadr" }
variable "MIRROR" { default = "docker.io" }
variable "VERSION" { default = "dev" }
variable "REVISION" { default = "unknown" }
variable "CREATED" { default = "unknown" }
variable "PLATFORMS" { default = "linux/amd64,linux/arm64" }

group "default" { targets = ["api", "platform", "intake", "screening", "publisher", "web", "careers"] }

target "_common" {
  context   = "."
  platforms = split(",", PLATFORMS)
  args      = { MIRROR = MIRROR, VERSION = VERSION, REVISION = REVISION, CREATED = CREATED }
}

target "_python" {
  inherits   = ["_common"]
  dockerfile = "deploy/docker/python.Dockerfile"
}

target "_next" {
  inherits   = ["_common"]
  dockerfile = "deploy/docker/next.Dockerfile"
}

target "api" {
  inherits = ["_python"]
  args     = { APP = "api" }
  tags     = ["${REGISTRY}/api:${TAG}"]
}

target "platform" {
  inherits = ["_python"]
  args = {
    APP          = "platform"
    APT_PACKAGES = "libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core tesseract-ocr tesseract-ocr-eng tesseract-ocr-fas"
  }
  tags = ["${REGISTRY}/platform:${TAG}"]
}

target "intake" {
  inherits = ["_python"]
  args     = { APP = "intake" }
  tags     = ["${REGISTRY}/intake:${TAG}"]
}

target "screening" {
  inherits = ["_python"]
  args     = { APP = "screening" }
  tags     = ["${REGISTRY}/screening:${TAG}"]
}

target "publisher" {
  inherits = ["_python"]
  args     = { APP = "publisher" }
  tags     = ["${REGISTRY}/publisher:${TAG}"]
}

target "web" {
  inherits = ["_next"]
  args     = { APP = "web", PORT = "3000" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/web:${TAG}"]
}

target "careers" {
  inherits = ["_next"]
  args     = { APP = "careers", PORT = "3100" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/careers:${TAG}"]
}
