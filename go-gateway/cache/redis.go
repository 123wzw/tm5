package cache

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"time"

	"github.com/go-redis/redis/v8"
)

type Cache struct {
	client *redis.Client
	ttl    time.Duration
}

type CacheEntry struct {
	Version string      `json:"version"`
	Query   string      `json:"query"`
	Results interface{} `json:"results"`
	Count   int         `json:"count"`
}

func New(addr, password string, db int, ttlSeconds int) *Cache {
	client := redis.NewClient(&redis.Options{
		Addr:     addr,
		Password: password,
		DB:       db,
	})

	return &Cache{
		client: client,
		ttl:    time.Duration(ttlSeconds) * time.Second,
	}
}

func GenerateCacheKey(version, query string) string {
	h := sha256.New()
	h.Write([]byte(version))
	h.Write([]byte{0x00})
	h.Write([]byte(query))
	hash := hex.EncodeToString(h.Sum(nil))
	return fmt.Sprintf("rule:v2:%s", hash)
}

func (c *Cache) generateKey(version, query string) string {
	return GenerateCacheKey(version, query)
}

func (c *Cache) Get(ctx context.Context, version, query string) (*CacheEntry, bool) {
	key := c.generateKey(version, query)

	data, err := c.client.Get(ctx, key).Bytes()
	if err != nil {
		return nil, false
	}

	var entry CacheEntry
	if err := json.Unmarshal(data, &entry); err != nil {
		return nil, false
	}

	return &entry, true
}

func (c *Cache) Set(ctx context.Context, version, query string, results interface{}, count int) error {
	key := c.generateKey(version, query)

	entry := CacheEntry{
		Version: version,
		Query:   query,
		Results: results,
		Count:   count,
	}

	data, err := json.Marshal(entry)
	if err != nil {
		return err
	}

	return c.client.Set(ctx, key, data, c.ttl).Err()
}

func (c *Cache) Delete(ctx context.Context, version, query string) error {
	key := c.generateKey(version, query)
	return c.client.Del(ctx, key).Err()
}

func (c *Cache) ClearByPattern(ctx context.Context, pattern string) error {
	iter := c.client.Scan(ctx, 0, pattern, 0).Iterator()
	for iter.Next(ctx) {
		if err := c.client.Del(ctx, iter.Val()).Err(); err != nil {
			return err
		}
	}
	return iter.Err()
}

func (c *Cache) ClearAll(ctx context.Context) error {
	return c.ClearByPattern(ctx, "rule:*")
}

func (c *Cache) Ping(ctx context.Context) error {
	return c.client.Ping(ctx).Err()
}
