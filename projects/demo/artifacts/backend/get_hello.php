<?php

class HelloController extends Controller {
    public function index() {
        return response()->json(['message' => 'Hello from the mock server']);
    }
}
