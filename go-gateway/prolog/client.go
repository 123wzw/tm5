package prolog

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"
)

type Client struct {
	baseURL    string
	httpClient *http.Client
}

type QueryRequest struct {
	Query   string `json:"query"`
	Version string `json:"version,omitempty"`
}

type QueryResponse struct {
	Status       string        `json:"status"`
	Query        string        `json:"query"`
	Results      []interface{} `json:"results"`
	Count        int           `json:"count"`
	RulesVersion string        `json:"rules_version"`
}

type LoadFactsRequest struct {
	Facts []string `json:"facts"`
}

type LoadFactsResponse struct {
	Status  string `json:"status"`
	Message string `json:"message"`
}

type ReloadRulesRequest struct {
	Version     string `json:"version"`
	HardRestart bool   `json:"hard_restart,omitempty"`
}

type ReloadRulesResponse struct {
	Status      string `json:"status"`
	Message     string `json:"message"`
	Version     string `json:"version"`
	HardRestart bool   `json:"hard_restart"`
}

type RestartEngineResponse struct {
	Status  string `json:"status"`
	Message string `json:"message"`
	Version string `json:"version"`
}

type HealthResponse struct {
	Status       string                 `json:"status"`
	RulesVersion string                 `json:"rules_version"`
	Stats        map[string]interface{} `json:"stats"`
}

func NewClient(host string, port int) *Client {
	return &Client{
		baseURL: fmt.Sprintf("http://%s:%d", host, port),
		httpClient: &http.Client{
			Timeout: 120 * time.Second,
		},
	}
}

func (c *Client) Query(query string) (*QueryResponse, error) {
	body, err := json.Marshal(QueryRequest{Query: query})
	if err != nil {
		return nil, fmt.Errorf("marshal query: %w", err)
	}

	url := fmt.Sprintf("%s/query", c.baseURL)
	req, err := http.NewRequest("POST", url, bytes.NewBuffer(body))
	if err != nil {
		return nil, fmt.Errorf("create request: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := c.httpClient.Do(req)
	if err != nil {
		return nil, fmt.Errorf("do request: %w", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		body, _ := io.ReadAll(resp.Body)
		return nil, fmt.Errorf("unexpected status %d: %s", resp.StatusCode, string(body))
	}

	var result QueryResponse
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		return nil, fmt.Errorf("decode response: %w", err)
	}

	return &result, nil
}

func (c *Client) LoadFacts(facts []string) (*LoadFactsResponse, error) {
	body, err := json.Marshal(LoadFactsRequest{Facts: facts})
	if err != nil {
		return nil, fmt.Errorf("marshal facts: %w", err)
	}

	url := fmt.Sprintf("%s/facts/load", c.baseURL)
	req, err := http.NewRequest("POST", url, bytes.NewBuffer(body))
	if err != nil {
		return nil, fmt.Errorf("create request: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := c.httpClient.Do(req)
	if err != nil {
		return nil, fmt.Errorf("do request: %w", err)
	}
	defer resp.Body.Close()

	var result LoadFactsResponse
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		return nil, fmt.Errorf("decode response: %w", err)
	}

	return &result, nil
}

func (c *Client) ReloadRules(version string) (*ReloadRulesResponse, error) {
	return c.ReloadRulesWithOptions(version, false)
}

func (c *Client) ReloadRulesWithHardRestart(version string) (*ReloadRulesResponse, error) {
	return c.ReloadRulesWithOptions(version, true)
}

func (c *Client) ReloadRulesWithOptions(version string, hardRestart bool) (*ReloadRulesResponse, error) {
	body, err := json.Marshal(ReloadRulesRequest{
		Version:     version,
		HardRestart: hardRestart,
	})
	if err != nil {
		return nil, fmt.Errorf("marshal reload request: %w", err)
	}

	url := fmt.Sprintf("%s/reload", c.baseURL)
	req, err := http.NewRequest("POST", url, bytes.NewBuffer(body))
	if err != nil {
		return nil, fmt.Errorf("create request: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := c.httpClient.Do(req)
	if err != nil {
		return nil, fmt.Errorf("do request: %w", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		body, _ := io.ReadAll(resp.Body)
		return nil, fmt.Errorf("unexpected status %d: %s", resp.StatusCode, string(body))
	}

	var result ReloadRulesResponse
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		return nil, fmt.Errorf("decode response: %w", err)
	}

	return &result, nil
}

func (c *Client) RestartEngine(version string) (*RestartEngineResponse, error) {
	body := map[string]string{"version": version}
	jsonBody, err := json.Marshal(body)
	if err != nil {
		return nil, fmt.Errorf("marshal restart request: %w", err)
	}

	url := fmt.Sprintf("%s/restart", c.baseURL)
	req, err := http.NewRequest("POST", url, bytes.NewBuffer(jsonBody))
	if err != nil {
		return nil, fmt.Errorf("create request: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := c.httpClient.Do(req)
	if err != nil {
		return nil, fmt.Errorf("do request: %w", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		body, _ := io.ReadAll(resp.Body)
		return nil, fmt.Errorf("unexpected status %d: %s", resp.StatusCode, string(body))
	}

	var result RestartEngineResponse
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		return nil, fmt.Errorf("decode response: %w", err)
	}

	return &result, nil
}

func (c *Client) Health() (*HealthResponse, error) {
	url := fmt.Sprintf("%s/health", c.baseURL)
	resp, err := c.httpClient.Get(url)
	if err != nil {
		return nil, fmt.Errorf("do request: %w", err)
	}
	defer resp.Body.Close()

	var result HealthResponse
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		return nil, fmt.Errorf("decode response: %w", err)
	}

	return &result, nil
}
