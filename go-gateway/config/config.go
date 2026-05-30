package config

import (
	"fmt"
	"github.com/spf13/viper"
)

type Config struct {
	Gateway   GatewayConfig   `mapstructure:"gateway"`
	Prolog    PrologConfig    `mapstructure:"prolog"`
	Redis     RedisConfig     `mapstructure:"redis"`
	Neo4j     Neo4jConfig     `mapstructure:"neo4j"`
	Rules     RulesConfig     `mapstructure:"rules"`
}

type GatewayConfig struct {
	Port                   int `mapstructure:"port"`
	MaxConcurrentInferences int `mapstructure:"max_concurrent_inferences"`
	CacheTTLSeconds        int `mapstructure:"cache_ttl_seconds"`
}

type PrologConfig struct {
	EngineHost string `mapstructure:"engine_host"`
	EnginePort int    `mapstructure:"engine_port"`
}

type RedisConfig struct {
	Addr     string `mapstructure:"addr"`
	Password string `mapstructure:"password"`
	DB       int    `mapstructure:"db"`
}

type Neo4jConfig struct {
	URI      string `mapstructure:"uri"`
	User     string `mapstructure:"user"`
	Password string `mapstructure:"password"`
}

type RulesConfig struct {
	Directory      string `mapstructure:"directory"`
	DefaultVersion string `mapstructure:"default_version"`
}

func Load(path string) (*Config, error) {
	viper.SetConfigFile(path)
	viper.SetConfigType("yaml")

	viper.SetDefault("gateway.port", 8080)
	viper.SetDefault("gateway.max_concurrent_inferences", 3)
	viper.SetDefault("gateway.cache_ttl_seconds", 300)
	viper.SetDefault("prolog.engine_host", "localhost")
	viper.SetDefault("prolog.engine_port", 5000)
	viper.SetDefault("redis.addr", "localhost:6379")
	viper.SetDefault("rules.directory", "./rules")
	viper.SetDefault("rules.default_version", "v1")

	if err := viper.ReadInConfig(); err != nil {
		return nil, fmt.Errorf("read config: %w", err)
	}

	var config Config
	if err := viper.Unmarshal(&config); err != nil {
		return nil, fmt.Errorf("unmarshal config: %w", err)
	}

	return &config, nil
}
