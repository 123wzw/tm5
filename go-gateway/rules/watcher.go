package rules

import (
	"context"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"sync"
	"time"
)

type Watcher struct {
	rulesDir    string
	onChange    func(version string)
	knownFiles  map[string]time.Time
	stopChan    chan struct{}
	mu          sync.RWMutex
	isWatching  bool
	pollInterval time.Duration
}

func NewWatcher(rulesDir string, onChange func(version string)) *Watcher {
	return &Watcher{
		rulesDir:     rulesDir,
		onChange:     onChange,
		knownFiles:   make(map[string]time.Time),
		stopChan:     make(chan struct{}),
		pollInterval: 2 * time.Second,
	}
}

func (w *Watcher) Start(ctx context.Context) error {
	w.mu.Lock()
	if w.isWatching {
		w.mu.Unlock()
		return fmt.Errorf("watcher already running")
	}
	w.isWatching = true
	w.mu.Unlock()

	if err := w.scanInitial(); err != nil {
		return err
	}

	go w.watchLoop(ctx)
	return nil
}

func (w *Watcher) Stop() {
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.isWatching {
		close(w.stopChan)
		w.isWatching = false
	}
}

func (w *Watcher) scanInitial() error {
	w.mu.Lock()
	defer w.mu.Unlock()

	files, err := filepath.Glob(filepath.Join(w.rulesDir, "rules_*.pl"))
	if err != nil {
		return err
	}

	for _, file := range files {
		info, err := os.Stat(file)
		if err == nil {
			w.knownFiles[file] = info.ModTime()
		}
	}

	return nil
}

func (w *Watcher) watchLoop(ctx context.Context) {
	ticker := time.NewTicker(w.pollInterval)
	defer ticker.Stop()

	for {
		select {
		case <-ctx.Done():
			return
		case <-w.stopChan:
			return
		case <-ticker.C:
			w.checkChanges()
		}
	}
}

func (w *Watcher) checkChanges() {
	w.mu.Lock()
	defer w.mu.Unlock()

	files, err := filepath.Glob(filepath.Join(w.rulesDir, "rules_*.pl"))
	if err != nil {
		log.Printf("Error globbing rules files: %v", err)
		return
	}

	currentFiles := make(map[string]bool)

	for _, file := range files {
		currentFiles[file] = true
		info, err := os.Stat(file)
		if err != nil {
			continue
		}

		oldTime, exists := w.knownFiles[file]
		if !exists || info.ModTime().After(oldTime) {
			w.knownFiles[file] = info.ModTime()
			version := w.extractVersion(file)
			log.Printf("Rule file changed: %s (version: %s)", file, version)
			if w.onChange != nil {
				go w.onChange(version)
			}
		}
	}

	for file := range w.knownFiles {
		if !currentFiles[file] {
			delete(w.knownFiles, file)
			version := w.extractVersion(file)
			log.Printf("Rule file deleted: %s (version: %s)", file, version)
		}
	}
}

func (w *Watcher) extractVersion(filename string) string {
	base := filepath.Base(filename)
	if len(base) > 6 && base[:6] == "rules_" {
		for i := 6; i < len(base); i++ {
			if base[i] == '.' {
				return base[6:i]
			}
		}
	}
	return "unknown"
}

func (w *Watcher) GetKnownVersions() []string {
	w.mu.RLock()
	defer w.mu.RUnlock()

	versions := make([]string, 0, len(w.knownFiles))
	for file := range w.knownFiles {
		versions = append(versions, w.extractVersion(file))
	}
	return versions
}
