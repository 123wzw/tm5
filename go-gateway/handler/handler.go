package handler

import (
	"context"
	"net/http"
	"time"

	"github.com/gin-gonic/gin"

	"rule-engine-gateway/cache"
	"rule-engine-gateway/concurrency"
	"rule-engine-gateway/prolog"
)

type Handler struct {
	prologClient *prolog.Client
	cache        *cache.Cache
	limiter      *concurrency.Limiter
}

type QueryRequest struct {
	Query   string `json:"query" binding:"required"`
	Version string `json:"version"`
}

type LoadFactsRequest struct {
	Facts []string `json:"facts" binding:"required"`
}

type ReloadRulesRequest struct {
	Version     string `json:"version"`
	HardRestart bool   `json:"hard_restart"`
}

func New(prologClient *prolog.Client, cache *cache.Cache, limiter *concurrency.Limiter) *Handler {
	return &Handler{
		prologClient: prologClient,
		cache:        cache,
		limiter:      limiter,
	}
}

func (h *Handler) Health(c *gin.Context) {
	ctx, cancel := context.WithTimeout(c.Request.Context(), 5*time.Second)
	defer cancel()

	prologHealth, _ := h.prologClient.Health()
	cacheStatus := "ok"
	if err := h.cache.Ping(ctx); err != nil {
		cacheStatus = "error"
	}

	c.JSON(http.StatusOK, gin.H{
		"status":       "ok",
		"prolog":       prologHealth,
		"cache":        cacheStatus,
		"queue_size":   h.limiter.CurrentQueueSize(),
		"max_concurrent": h.limiter.MaxConcurrency(),
	})
}

func (h *Handler) Query(c *gin.Context) {
	var req QueryRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{
			"status":  "error",
			"message": "Invalid request body",
			"error":   err.Error(),
		})
		return
	}

	ctx, cancel := context.WithTimeout(c.Request.Context(), 30*time.Second)
	defer cancel()

	version := req.Version
	if version == "" {
		version = "v1"
	}

	if entry, found := h.cache.Get(ctx, version, req.Query); found {
		c.JSON(http.StatusOK, gin.H{
			"status":       "ok",
			"query":        req.Query,
			"results":      entry.Results,
			"count":        entry.Count,
			"rules_version": version,
			"cached":       true,
		})
		return
	}

	task := func() (interface{}, int, error) {
		result, err := h.prologClient.Query(req.Query)
		if err != nil {
			return nil, 0, err
		}
		return result.Results, result.Count, nil
	}

	results, count, err := h.limiter.Execute(ctx, task)
	if err != nil {
		c.JSON(http.StatusServiceUnavailable, gin.H{
			"status":  "error",
			"message": "Query execution failed",
			"error":   err.Error(),
		})
		return
	}

	h.cache.Set(ctx, version, req.Query, results, count)

	c.JSON(http.StatusOK, gin.H{
		"status":       "ok",
		"query":        req.Query,
		"results":      results,
		"count":        count,
		"rules_version": version,
		"cached":       false,
	})
}

func (h *Handler) LoadFacts(c *gin.Context) {
	var req LoadFactsRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{
			"status":  "error",
			"message": "Invalid request body",
			"error":   err.Error(),
		})
		return
	}

	result, err := h.prologClient.LoadFacts(req.Facts)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{
			"status":  "error",
			"message": "Failed to load facts",
			"error":   err.Error(),
		})
		return
	}

	c.JSON(http.StatusOK, gin.H{
		"status":  "ok",
		"message": result.Message,
	})
}

func (h *Handler) ReloadRules(c *gin.Context) {
	var req ReloadRulesRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{
			"status":  "error",
			"message": "Invalid request body",
			"error":   err.Error(),
		})
		return
	}

	var result *prolog.ReloadRulesResponse
	var err error

	if req.HardRestart {
		result, err = h.prologClient.ReloadRulesWithHardRestart(req.Version)
	} else {
		result, err = h.prologClient.ReloadRules(req.Version)
	}

	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{
			"status":  "error",
			"message": "Failed to reload rules",
			"error":   err.Error(),
		})
		return
	}

	ctx, cancel := context.WithTimeout(c.Request.Context(), 30*time.Second)
	defer cancel()
	h.cache.ClearAll(ctx)

	c.JSON(http.StatusOK, gin.H{
		"status":       "ok",
		"message":      result.Message,
		"version":      result.Version,
		"hard_restart":  result.HardRestart,
	})
}

func (h *Handler) RestartEngine(c *gin.Context) {
	var req ReloadRulesRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{
			"status":  "error",
			"message": "Invalid request body",
			"error":   err.Error(),
		})
		return
	}

	result, err := h.prologClient.RestartEngine(req.Version)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{
			"status":  "error",
			"message": "Failed to restart engine",
			"error":   err.Error(),
		})
		return
	}

	ctx, cancel := context.WithTimeout(c.Request.Context(), 30*time.Second)
	defer cancel()
	h.cache.ClearAll(ctx)

	c.JSON(http.StatusOK, gin.H{
		"status":  "ok",
		"message": result.Message,
		"version": result.Version,
	})
}

func (h *Handler) ClearCache(c *gin.Context) {
	ctx, cancel := context.WithTimeout(c.Request.Context(), 5*time.Second)
	defer cancel()

	if err := h.cache.ClearAll(ctx); err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{
			"status":  "error",
			"message": "Failed to clear cache",
			"error":   err.Error(),
		})
		return
	}

	c.JSON(http.StatusOK, gin.H{
		"status":  "ok",
		"message": "Cache cleared",
	})
}

func (h *Handler) ComplianceCheck(c *gin.Context) {
	ctx, cancel := context.WithTimeout(c.Request.Context(), 30*time.Second)
	defer cancel()

	version := c.DefaultQuery("version", "v1")
	query := "get_all_violations(Violations)"

	if entry, found := h.cache.Get(ctx, version, query); found {
		c.JSON(http.StatusOK, gin.H{
			"status":       "ok",
			"violations":   entry.Results,
			"count":        entry.Count,
			"rules_version": version,
			"cached":       true,
		})
		return
	}

	task := func() (interface{}, int, error) {
		result, err := h.prologClient.Query(query)
		if err != nil {
			return nil, 0, err
		}
		return result.Results, result.Count, nil
	}

	results, count, err := h.limiter.Execute(ctx, task)
	if err != nil {
		c.JSON(http.StatusServiceUnavailable, gin.H{
			"status":  "error",
			"message": "Compliance check failed",
			"error":   err.Error(),
		})
		return
	}

	h.cache.Set(ctx, version, query, results, count)

	c.JSON(http.StatusOK, gin.H{
		"status":       "ok",
		"violations":   results,
		"count":        count,
		"rules_version": version,
		"cached":       false,
	})
}
