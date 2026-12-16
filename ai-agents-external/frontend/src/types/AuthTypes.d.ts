interface AuthRequest {
	client_id: string;
	client_secret: string;
	audience: string;
	grant_type: string;
}

interface AuthResponse {
	access_token: string;
	expires_in: number;
	token_type: string;
}
