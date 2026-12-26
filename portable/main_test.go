package main

import "testing"

func TestCommands(t *testing.T) {
	for _, c := range []command{
		{Action: "status"}, {Action: "start", Pair: []string{"a", "b"}},
		{Action: "volume", ID: "a", Level: 0}, {Action: "volume", ID: "b", Level: 100},
	} {
		if validate(c) != nil {
			t.Errorf("valid input rejected: %v", c)
		}
	}
	for _, c := range []command{
		{Action: "start"}, {Action: "start", Pair: []string{"a", "a"}}, {Action: "start", Pair: []string{"a", ""}},
		{Action: "volume", ID: "a", Level: -1}, {Action: "volume", ID: "a", Level: 101}, {Action: "volume", Level: 40}, {Action: "unknown"},
	} {
		if validate(c) == nil {
			t.Errorf("invalid input accepted: %v", c)
		}
	}
}
