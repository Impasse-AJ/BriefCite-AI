package com.briefcite.api;

import java.util.Locale;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;

@Component
public class InitialAdmin implements ApplicationRunner {
    private final JdbcTemplate jdbc;
    private final PasswordEncoder passwords;
    private final String email;
    private final String password;

    public InitialAdmin(JdbcTemplate jdbc, PasswordEncoder passwords,
            @Value("${admin.initial.email}") String email,
            @Value("${admin.initial.password}") String password) {
        this.jdbc = jdbc;
        this.passwords = passwords;
        this.email = email;
        this.password = password;
    }

    @Override
    public void run(ApplicationArguments args) {
        Long count = jdbc.queryForObject("SELECT count(*) FROM users", Long.class);
        if (count != null && count > 0) {
            return;
        }
        if (email.isBlank() || password.length() < 12 || password.startsWith("replace-with-")) {
            throw new IllegalStateException("Set ADMIN_INITIAL_EMAIL and a strong ADMIN_INITIAL_PASSWORD");
        }
        UUID adminId = UUID.randomUUID();
        jdbc.update("INSERT INTO users (id, email, password_hash, name, role, enabled) "
                        + "VALUES (?, ?, ?, ?, 'ADMIN', true)",
                adminId, email.trim().toLowerCase(Locale.ROOT),
                passwords.encode(password), "Administrador");
        // On an empty database the demo cases are migrated before any user exists,
        // so nobody could open them. Real cases never carry is_demo.
        jdbc.update("INSERT INTO case_access (case_id, user_id) "
                + "SELECT id, ? FROM cases WHERE is_demo ON CONFLICT DO NOTHING", adminId);
    }
}
