package concurrency

import (
	"context"
	"time"
)

type Limiter struct {
	semaphore chan struct{}
	timeout   time.Duration
}

type InferenceTask struct {
	ID      string
	Query   string
	Version string
}

type InferenceResult struct {
	TaskID  string
	Results interface{}
	Count   int
	Error   error
}

func New(maxConcurrent int, timeoutSeconds int) *Limiter {
	return &Limiter{
		semaphore: make(chan struct{}, maxConcurrent),
		timeout:   time.Duration(timeoutSeconds) * time.Second,
	}
}

func (l *Limiter) Acquire(ctx context.Context) error {
	select {
	case l.semaphore <- struct{}{}:
		return nil
	case <-ctx.Done():
		return ctx.Err()
	case <-time.After(l.timeout):
		return context.DeadlineExceeded
	}
}

func (l *Limiter) Release() {
	<-l.semaphore
}

func (l *Limiter) Execute(ctx context.Context, task func() (interface{}, int, error)) (interface{}, int, error) {
	if err := l.Acquire(ctx); err != nil {
		return nil, 0, err
	}
	defer l.Release()

	resultChan := make(chan struct {
		results interface{}
		count   int
		err     error
	}, 1)

	go func() {
		results, count, err := task()
		resultChan <- struct {
			results interface{}
			count   int
			err     error
		}{results, count, err}
	}()

	select {
	case res := <-resultChan:
		return res.results, res.count, res.err
	case <-ctx.Done():
		return nil, 0, ctx.Err()
	}
}

func (l *Limiter) CurrentQueueSize() int {
	return len(l.semaphore)
}

func (l *Limiter) MaxConcurrency() int {
	return cap(l.semaphore)
}
