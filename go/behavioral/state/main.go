package main

import (
	"fmt"
	"strings"
	"time"
)

// State Pattern
// Scenario: CI/CD pipeline job lifecycle
// Problem: A CI/CD job passes through many states: Queued -> Running -> (Passed
// | Failed | Cancelled). Each state permits different actions (a queued job can
// be cancelled but not retried; a failed job can be retried but not cancelled).
// Encoding all of this with if/switch chains in one struct creates an unmaintainable
// god-object that violates the open/closed principle.
//
// Go approach: Each state is a struct that implements the JobState interface.
// The Job (context) delegates all actions to its current state. Transitions are
// explicit method calls that replace the current state pointer. This keeps each
// state self-contained and trivially testable in isolation.

// ---------- Job context ----------

// Job is the context object whose behavior changes with its state.
type Job struct {
	ID        string
	Name      string
	state     JobState
	logs      []string
	startedAt time.Time
	endedAt   time.Time
	retries   int
}

func NewJob(id, name string) *Job {
	j := &Job{ID: id, Name: name}
	j.state = &QueuedState{job: j}
	return j
}

func (j *Job) SetState(s JobState) {
	fmt.Printf("  [%s] state: %s -> %s\n", j.ID, j.state.Name(), s.Name())
	j.state = s
}

func (j *Job) AppendLog(line string) {
	j.logs = append(j.logs, fmt.Sprintf("[%s] %s", time.Now().Format("15:04:05"), line))
}

// Delegated actions — callers interact only with Job, never with state structs.
func (j *Job) Start()   { j.state.Start() }
func (j *Job) Cancel()  { j.state.Cancel() }
func (j *Job) Fail(err string) { j.state.Fail(err) }
func (j *Job) Pass()    { j.state.Pass() }
func (j *Job) Retry()   { j.state.Retry() }

func (j *Job) Status() string { return j.state.Name() }

func (j *Job) Summary() {
	fmt.Printf("\n=== Job %s (%s) ===\n", j.ID, j.Name)
	fmt.Printf("  Status:  %s\n", j.state.Name())
	fmt.Printf("  Retries: %d\n", j.retries)
	if !j.startedAt.IsZero() {
		fmt.Printf("  Started: %s\n", j.startedAt.Format("15:04:05"))
	}
	if !j.endedAt.IsZero() {
		fmt.Printf("  Ended:   %s\n", j.endedAt.Format("15:04:05"))
	}
	if len(j.logs) > 0 {
		fmt.Println("  Logs:")
		for _, l := range j.logs {
			fmt.Printf("    %s\n", l)
		}
	}
}

// ---------- State interface ----------

// JobState defines all possible actions. States that don't support an action
// print a warning rather than panicking.
type JobState interface {
	Name() string
	Start()
	Cancel()
	Fail(err string)
	Pass()
	Retry()
}

// ---------- baseState provides default "not allowed" implementations ----------

type baseState struct {
	job *Job
}

func (b *baseState) notAllowed(action string) {
	fmt.Printf("  [%s] action %q not allowed in state %q\n", b.job.ID, action, b.job.state.Name())
}

func (b *baseState) Start()        { b.notAllowed("start") }
func (b *baseState) Cancel()       { b.notAllowed("cancel") }
func (b *baseState) Fail(string)   { b.notAllowed("fail") }
func (b *baseState) Pass()         { b.notAllowed("pass") }
func (b *baseState) Retry()        { b.notAllowed("retry") }

// ---------- Concrete States ----------

// QueuedState: job is waiting to be picked up by a runner.
type QueuedState struct{ baseState }

func (s *QueuedState) Name() string { return "queued" }

func (s *QueuedState) Start() {
	s.job.startedAt = time.Now()
	s.job.AppendLog("Runner picked up job")
	s.job.SetState(&RunningState{baseState: baseState{s.job}})
}

func (s *QueuedState) Cancel() {
	s.job.endedAt = time.Now()
	s.job.AppendLog("Job cancelled before start")
	s.job.SetState(&CancelledState{baseState: baseState{s.job}})
}

// RunningState: job is actively executing on a runner.
type RunningState struct{ baseState }

func (s *RunningState) Name() string { return "running" }

func (s *RunningState) Cancel() {
	s.job.endedAt = time.Now()
	s.job.AppendLog("Job cancelled mid-run (runner received SIGTERM)")
	s.job.SetState(&CancelledState{baseState: baseState{s.job}})
}

func (s *RunningState) Fail(err string) {
	s.job.endedAt = time.Now()
	s.job.AppendLog(fmt.Sprintf("Job failed: %s", err))
	s.job.SetState(&FailedState{baseState: baseState{s.job}})
}

func (s *RunningState) Pass() {
	s.job.endedAt = time.Now()
	s.job.AppendLog("All steps completed successfully")
	s.job.SetState(&PassedState{baseState: baseState{s.job}})
}

// PassedState: job completed successfully — terminal, no further transitions.
type PassedState struct{ baseState }

func (s *PassedState) Name() string { return "passed" }

// FailedState: job finished with an error — can be retried.
type FailedState struct{ baseState }

func (s *FailedState) Name() string { return "failed" }

const maxRetries = 3

func (s *FailedState) Retry() {
	if s.job.retries >= maxRetries {
		fmt.Printf("  [%s] max retries (%d) reached — cannot retry\n", s.job.ID, maxRetries)
		return
	}
	s.job.retries++
	s.job.startedAt = time.Now()
	s.job.endedAt = time.Time{}
	s.job.AppendLog(fmt.Sprintf("Retry attempt #%d", s.job.retries))
	s.job.SetState(&QueuedState{baseState: baseState{s.job}})
}

// CancelledState: job was cancelled — terminal.
type CancelledState struct{ baseState }

func (s *CancelledState) Name() string { return "cancelled" }

// ---------- Pipeline (manages multiple jobs) ----------

type Pipeline struct {
	Name string
	Jobs []*Job
}

func NewPipeline(name string) *Pipeline { return &Pipeline{Name: name} }

func (p *Pipeline) AddJob(j *Job) { p.Jobs = append(p.Jobs, j) }

func (p *Pipeline) StatusLine() string {
	statuses := make([]string, len(p.Jobs))
	for i, j := range p.Jobs {
		statuses[i] = fmt.Sprintf("%s:%s", j.ID, j.Status())
	}
	return fmt.Sprintf("Pipeline(%s) [%s]", p.Name, strings.Join(statuses, " | "))
}

// ---------- main ----------

func main() {
	fmt.Println("=== State Pattern: CI/CD Job Lifecycle ===\n")

	// Scenario 1: happy path
	fmt.Println("--- Scenario 1: happy path (queued -> running -> passed) ---")
	job1 := NewJob("job-001", "test-suite")
	fmt.Printf("  initial status: %s\n", job1.Status())
	job1.Start()
	job1.AppendLog("Running unit tests...")
	job1.AppendLog("100/100 tests passed")
	job1.Pass()
	job1.Summary()

	// Scenario 2: failure with retry
	fmt.Println("\n--- Scenario 2: failure with retry ---")
	job2 := NewJob("job-002", "integration-tests")
	job2.Start()
	job2.AppendLog("Starting Docker containers...")
	job2.Fail("docker: cannot connect to daemon")
	// Try invalid action from failed state
	job2.Cancel()
	// Retry
	job2.Retry()
	job2.Start()
	job2.AppendLog("Docker daemon recovered, retrying...")
	job2.Pass()
	job2.Summary()

	// Scenario 3: cancelled mid-run
	fmt.Println("\n--- Scenario 3: cancelled mid-run ---")
	job3 := NewJob("job-003", "deploy-prod")
	job3.Start()
	job3.AppendLog("Running pre-deploy checks...")
	job3.Cancel()
	// Try invalid action after cancel
	job3.Pass()
	job3.Summary()

	// Scenario 4: max retry exhaustion
	fmt.Println("\n--- Scenario 4: retry exhaustion ---")
	job4 := NewJob("job-004", "flaky-test")
	for i := 0; i <= maxRetries; i++ {
		job4.Start()
		job4.Fail(fmt.Sprintf("attempt %d: timeout", i+1))
		job4.Retry()
	}
	job4.Summary()

	// Pipeline overview
	fmt.Println("\n--- Pipeline overview ---")
	pipe := NewPipeline("release-v2.4")
	pipe.AddJob(job1)
	pipe.AddJob(job2)
	pipe.AddJob(job3)
	pipe.AddJob(job4)
	fmt.Println(" ", pipe.StatusLine())
}
