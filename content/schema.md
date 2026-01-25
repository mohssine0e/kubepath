# kubepath Content Schema

This document describes the YAML schema for chapter content files.

## File Location

Chapter files are stored in `content/chapters/` with the naming convention:
```
{chapter_number:02d}-{chapter-slug}.yaml
```

Example: `01-kubernetes-basics.yaml`

## Schema

### Chapter Metadata (Required)

```yaml
chapter:
  number: 1                           # Chapter number (integer)
  title: "Kubernetes Basics"          # Display title
  description: "Introduction to K8s"  # Short description
```

### Concepts Section (Required for Slice 1)

```yaml
concepts:
  - title: "Concept Title"            # Required: concept title
    content: |                        # Required: markdown content
      **Bold text** and _italic_.

      - Bullet point 1
      - Bullet point 2
    key_points:                       # Optional: summary points
      - "Key point 1"
      - "Key point 2"
```

## Example Chapter File

```yaml
chapter:
  number: 1
  title: "Kubernetes Basics"
  description: "Introduction to Kubernetes"

concepts:
  - title: "What is Kubernetes?"
    content: |
      **Kubernetes** (K8s) is an open-source container orchestration platform.

      It helps you:
      - Deploy containerized applications
      - Scale applications automatically
      - Manage application lifecycle
    key_points:
      - "Kubernetes orchestrates containers"
      - "Automates deployment and scaling"
      - "Manages containerized applications"

  - title: "Core Components"
    content: |
      Kubernetes has several core components:

      **Control Plane:**
      - API Server
      - Scheduler
      - Controller Manager
      - etcd

      **Worker Nodes:**
      - kubelet
      - Container runtime
      - kube-proxy
    key_points:
      - "Control plane manages the cluster"
      - "Worker nodes run your applications"
```

## Validation Rules

1. `chapter.number` must be a positive integer
2. `chapter.title` must be a non-empty string
3. `concepts` must be a non-empty array
4. Each concept must have `title` and `content` fields
5. `key_points` is optional but must be an array of strings if present

## Future Sections (Slices 2-4)

The following sections will be added in future vertical slices:

- `command_practice` - Slice 2
- `scenarios` - Slice 3
- `quiz` - Slice 4
