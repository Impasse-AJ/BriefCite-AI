package com.briefcite.api;

import com.fasterxml.jackson.core.StreamReadConstraints;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.jackson.Jackson2ObjectMapperBuilderCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.util.unit.DataSize;

@Configuration
public class JsonConfiguration {
    @Bean
    Jackson2ObjectMapperBuilderCustomizer documentBase64JsonLimit(
            @Value("${documents.max-size}") DataSize maximumDocumentSize) {
        long bytes = maximumDocumentSize.toBytes();
        long encodedLength = ((bytes + 2) / 3) * 4 + 1024;
        int maximumStringLength = (int) Math.min(encodedLength, Integer.MAX_VALUE);
        return builder -> builder.postConfigurer(mapper -> mapper.getFactory().setStreamReadConstraints(
                StreamReadConstraints.builder().maxStringLength(maximumStringLength).build()));
    }
}
