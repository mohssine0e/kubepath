# Stop Watching Kubernetes Tutorials. Start Doing.

**Why I built Kubepath: An interactive CLI that teaches Kubernetes by making you fix real broken deployments.**

---

## Kubernetes Isn't Going Anywhere

Container orchestration has become the backbone of modern infrastructure. Whether you're deploying microservices, managing ML pipelines, or scaling web applications, Kubernetes is everywhere:

- 96% of organizations are using or evaluating Kubernetes
- CKAD certification holders command 20-30% higher salaries
- Every major cloud provider offers managed Kubernetes

The question isn't *if* you should learn Kubernetes. It's *how*.

---

## The Problem with Learning Kubernetes Today

Let's be honest about the current state of Kubernetes education:

**Video tutorials are passive.** You watch someone type `kubectl apply -f deployment.yaml` for 45 minutes, feel productive, then realize you can't remember any of it the next day.

**Documentation is overwhelming.** The official Kubernetes docs are comprehensive but dense. Reading about Pod lifecycle doesn't prepare you for debugging a CrashLoopBackOff at 2 AM.

**Environment setup is painful.** Before you write your first Pod, you need Docker, minikube, kubectl, and 30 minutes of troubleshooting why your cluster won't start.

**Most courses lack real practice.** They teach you what a Deployment *is*, not how to fix one when it's broken.

**There's no feedback loop.** You run a command, something happens (or doesn't), and you have no idea if you did it right.

---

## Introducing Kubepath

Kubepath is a free, open-source CLI application that teaches Kubernetes directly in your terminal. No browser tabs. No video player. Just you, your terminal, and real `kubectl` commands.

**GitHub:** [https://github.com/nithin-nk/kubepath](https://github.com/nithin-nk/kubepath)

**Requires Python 3.12 or above**

```bash
# Create a virtual environment
python3.12 -m venv ~/kubepath-env

# Activate it
source ~/kubepath-env/bin/activate

# Install kubepath
pip install kubepath

# Start learning!
kubepath
```

---

## What Makes Kubepath Different

### Learn by Breaking (and Fixing) Things

Every chapter follows a proven structure:

```
Concepts    ->  Understand the theory
Practice    ->  Run basic kubectl commands
Scenarios   ->  Debug actual broken deployments
Quiz        ->  Test your knowledge
```

The magic is in the **Scenarios** section. We deploy *intentionally broken* resources to your cluster. Your job? Figure out what's wrong and fix it.

- A Pod stuck in ImagePullBackOff
- A Deployment that won't scale
- A Service that can't reach its backend
- A ConfigMap with the wrong data

These aren't hypothetical problems. They're the exact issues you'll face in production.

### AI-Powered Hints When You're Stuck

Stuck on a debugging scenario? Press `?` to get an intelligent hint powered by Google Gemini. The AI analyzes your cluster state and guides you toward the solution without giving away the answer.

```
Hint: The Pod is failing to pull the image. Check if the image name
is spelled correctly using `kubectl describe pod <pod-name>`.
```

It's like having a senior engineer looking over your shoulder, ready to help when you need it.

### Start Without a Cluster

Don't have Docker and minikube set up yet? No problem.

Kubepath lets you learn concepts and take quizzes immediately. The theory sections work without any cluster. Set up the hands-on environment later when you're ready.

```
[1] Full Experience (Recommended)
    Learn concepts + hands-on practice with real kubectl
    Requires: Docker, kubectl, minikube

[2] Theory Only
    Learn concepts and take quizzes
    No Kubernetes setup needed
```

### Gamification That Actually Works

Learning Kubernetes shouldn't feel like a chore. Kubepath includes:

- **12 Levels**: Progress from "Pod Seedling" to "Kubernetes Kurator"
- **Daily Streaks**: Build consistency with streak tracking (3, 7, 14, 30, 100 days)
- **Points System**: Earn points for correct answers, lose points for hints
- **Social Sharing**: Share your achievements on X, LinkedIn, and Instagram

```
+=======================================================+
|           *** LEVEL UP! ***                           |
|      You are now a Service Scout!                     |
|                 Level 5                               |
+=======================================================+
```

There's something deeply satisfying about maintaining a 30-day learning streak.

---

## CKAD-Aligned Curriculum

Kubepath covers all 6 CKAD exam domains across 38 chapters:

| Module | Topics |
|--------|--------|
| **Core Concepts** | Pods, Deployments, ReplicaSets, Services |
| **Configuration** | ConfigMaps, Secrets, Environment Variables |
| **Multi-Container Pods** | Sidecar, Ambassador, Adapter patterns |
| **Observability** | Logging, Liveness & Readiness Probes, Monitoring |
| **Pod Design** | Jobs, CronJobs, Labels, Selectors, Annotations |
| **Services & Networking** | ClusterIP, NodePort, LoadBalancer, Ingress, NetworkPolicies |

By the time you complete Kubepath, you'll have the hands-on experience needed to pass the CKAD exam.

---

## Real Scenarios, Real Learning

Here's an example debugging scenario from Chapter 3:

```yaml
# A broken deployment is applied to your cluster
# Your mission: Find and fix the issue

apiVersion: apps/v1
kind: Deployment
metadata:
  name: web-app
spec:
  replicas: 3
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: webapp  # Bug: label mismatch!
    spec:
      containers:
      - name: nginx
        image: nginx:latest
```

You run `kubectl get pods` and see... nothing. No Pods created. Why?

This is exactly how you learn in production. Something breaks, you investigate, you fix it, and the lesson sticks forever.

---

## Contribute to Kubepath

**GitHub:** [https://github.com/nithin-nk/kubepath](https://github.com/nithin-nk/kubepath)

Kubepath is open source under the Apache 2.0 license. We welcome contributions:

- **Add new chapters** covering advanced topics
- **Create debugging scenarios** based on real-world issues you've faced
- **Improve documentation** and user experience
- **Report bugs** and suggest features

Star the repo, fork it, or open an issue. Every contribution helps!

---

## Final Thoughts

Kubernetes is complex, but learning it doesn't have to be painful. The best way to master it is by doing, by breaking things, by fixing them, and by building muscle memory through repetition.

Kubepath brings that hands-on experience directly to your terminal. No videos. No passive reading. Just you and real `kubectl` commands.

**Ready to master Kubernetes?**

```bash
python3.12 -m venv ~/kubepath-env && source ~/kubepath-env/bin/activate && pip install kubepath && kubepath
```

---

*What do you think? Have you tried interactive learning tools for Kubernetes before? I'd love to hear your feedback in the comments or on [GitHub](https://github.com/nithin-nk/kubepath/issues).*

*If you found this useful, share it with a friend who's learning Kubernetes. Let's make container orchestration accessible to everyone.*
