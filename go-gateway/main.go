package main

import (
	"context"
	"fmt"
	"log"
	"os"
	"os/signal"
	"syscall"

	"github.com/gin-gonic/gin"

	"rule-engine-gateway/cache"
	"rule-engine-gateway/config"
	"rule-engine-gateway/concurrency"
	"rule-engine-gateway/handler"
	"rule-engine-gateway/prolog"
	"rule-engine-gateway/rules"
)

func main() {
	configPath := "../config/config.yaml"
	if len(os.Args) > 1 {
		configPath = os.Args[1]
	}

	cfg, err := config.Load(configPath)
	if err != nil {
		log.Fatalf("Failed to load config: %v", err)
	}

	prologClient := prolog.NewClient(cfg.Prolog.EngineHost, cfg.Prolog.EnginePort)

	redisCache := cache.New(
		cfg.Redis.Addr,
		cfg.Redis.Password,
		cfg.Redis.DB,
		cfg.Gateway.CacheTTLSeconds,
	)

	limiter := concurrency.New(
		cfg.Gateway.MaxConcurrentInferences,
		30,
	)

	h := handler.New(prologClient, redisCache, limiter)

	onRuleChange := func(version string) {
		log.Printf("Rule change detected for version %s, triggering hard restart...", version)
		if _, err := prologClient.ReloadRulesWithHardRestart(version); err != nil {
			log.Printf("Failed to hard restart with new rules: %v", err)
		} else {
			ctx := context.Background()
			redisCache.ClearAll(ctx)
			log.Printf("Prolog engine hard restarted with new rules and cache cleared")
		}
	}

	watcher := rules.NewWatcher(cfg.Rules.Directory, onRuleChange)
	if err := watcher.Start(context.Background()); err != nil {
		log.Printf("Warning: Failed to start rules watcher: %v", err)
	}
	defer watcher.Stop()

	gin.SetMode(gin.ReleaseMode)
	r := gin.Default()

	r.Use(func(c *gin.Context) {
		c.Writer.Header().Set("Access-Control-Allow-Origin", "*")
		c.Writer.Header().Set("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
		c.Writer.Header().Set("Access-Control-Allow-Headers", "Content-Type")
		if c.Request.Method == "OPTIONS" {
			c.AbortWithStatus(204)
			return
		}
		c.Next()
	})

	api := r.Group("/api/v1")
	{
		api.GET("/health", h.Health)
		api.POST("/query", h.Query)
		api.POST("/facts/load", h.LoadFacts)
		api.POST("/rules/reload", h.ReloadRules)
		api.POST("/engine/restart", h.RestartEngine)
		api.POST("/cache/clear", h.ClearCache)
		api.GET("/compliance", h.ComplianceCheck)
	}

	serverAddr := fmt.Sprintf(":%d", cfg.Gateway.Port)
	log.Printf("Starting Rule Engine Gateway on %s", serverAddr)
	log.Printf("  - Max concurrent inferences: %d", cfg.Gateway.MaxConcurrentInferences)
	log.Printf("  - Cache TTL: %d seconds", cfg.Gateway.CacheTTLSeconds)
	log.Printf("  - Prolog engine: %s:%d", cfg.Prolog.EngineHost, cfg.Prolog.EnginePort)
	log.Printf("  - Rules directory: %s", cfg.Rules.Directory)

	go func() {
		if err := r.Run(serverAddr); err != nil {
			log.Fatalf("Failed to start server: %v", err)
		}
	}()

	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	<-quit

	log.Println("Shutting down gateway...")
	log.Println("Gateway stopped")
}
