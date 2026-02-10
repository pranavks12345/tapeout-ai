module motor_controller(
    input clk,
    input rst_n,
    input [7:0] target_speed,
    input [7:0] sensor_speed,
    input enable,
    input fault_clear,
    output reg [7:0] pwm_duty,
    output reg pwm_out,
    output reg fault,
    output reg [2:0] status
);

    // POWER OPT: FSM re-encoding to Gray code
    localparam IDLE      = 3'b000;
    localparam STARTUP   = 3'b001;
    localparam RUNNING   = 3'b011;
    localparam BRAKING   = 3'b010;
    localparam FAULT_ST  = 3'b110;
    localparam COOLDOWN  = 3'b111;

    reg [2:0] state, next_state;

    // PWM generation
    reg [7:0] pwm_counter;
    reg [7:0] ramp_counter;

    // Speed regulation (PI controller)
    reg [8:0] speed_error;         // signed error
    reg [8:0] error_sum;
    reg [7:0] correction;

    // Fault detection
    reg [3:0] fault_counter;
    reg [7:0] prev_speed;
    reg stall_detected;
    reg overcurrent;

    // Thermal management
    reg [7:0] duty_limit;
    reg [5:0] thermal_counter;

    // POWER OPT: clock gating enables
    wire speed_error_enable;
    wire error_sum_enable;
    wire pwm_counter_enable;

    // POWER OPT: clock gating logic
    reg speed_error_latch;
    reg error_sum_latch;
    reg pwm_counter_latch;
    wire speed_error_clk;
    wire error_sum_clk;
    wire pwm_counter_clk;

    assign speed_error_enable = (state == RUNNING);
    assign error_sum_enable = (state == RUNNING);
    assign pwm_counter_enable = 1'b1;

    always @(clk or speed_error_enable) begin
        if (!clk)
            speed_error_latch <= speed_error_enable;
    end

    always @(clk or error_sum_enable) begin
        if (!clk)
            error_sum_latch <= error_sum_enable;
    end

    always @(clk or pwm_counter_enable) begin
        if (!clk)
            pwm_counter_latch <= pwm_counter_enable;
    end

    assign speed_error_clk = clk & speed_error_latch;
    assign error_sum_clk = clk & error_sum_latch;
    assign pwm_counter_clk = clk & pwm_counter_latch;

    // PWM output generation
    always @(posedge pwm_counter_clk or negedge rst_n) begin
        if (!rst_n) begin
            pwm_counter <= 8'b0;
            pwm_out <= 1'b0;
        end else begin
            pwm_counter <= pwm_counter + 1;
            pwm_out <= (pwm_counter < pwm_duty) ? 1'b1 : 1'b0;
        end
    end

    // Main FSM - sequential
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            pwm_duty <= 8'b0;
            fault <= 1'b0;
            status <= 3'b0;
            ramp_counter <= 8'b0;
            correction <= 8'b0;
            fault_counter <= 4'b0;
            prev_speed <= 8'b0;
            stall_detected <= 1'b0;
            overcurrent <= 1'b0;
            duty_limit <= 8'hE0;
            thermal_counter <= 6'b0;
        end else begin
            state <= next_state;
            status <= state;
            prev_speed <= sensor_speed;

            case (state)
                IDLE: begin
                    pwm_duty <= 8'b0;
                    fault <= 1'b0;
                    ramp_counter <= 8'b0;
                    fault_counter <= 4'b0;
                end

                STARTUP: begin
                    // Soft start: ramp up PWM gradually
                    if (ramp_counter < target_speed) begin
                        ramp_counter <= ramp_counter + 1;
                        pwm_duty <= ramp_counter;
                    end
                end

                RUNNING: begin
                    // Proportional term
                    if (speed_error[8])  // negative error (too fast)
                        correction <= (~speed_error[7:0]) >> 2;
                    else                 // positive error (too slow)
                        correction <= speed_error[7:0] >> 2;

                    // Apply correction with duty limit
                    if (speed_error[8])
                        pwm_duty <= (pwm_duty > correction) ? pwm_duty - correction : 8'b0;
                    else
                        pwm_duty <= (pwm_duty + correction < duty_limit) ? 
                                    pwm_duty + correction : duty_limit;

                    // Fault: stall detection (speed stuck at 0)
                    if (sensor_speed == 0 && pwm_duty > 8'h40) begin
                        fault_counter <= fault_counter + 1;
                        if (fault_counter >= 4'd10)
                            stall_detected <= 1'b1;
                    end else begin
                        fault_counter <= 4'b0;
                        stall_detected <= 1'b0;
                    end

                    // Thermal derating
                    thermal_counter <= thermal_counter + 1;
                    if (thermal_counter == 0)
                        duty_limit <= (pwm_duty > 8'hC0) ? duty_limit - 1 : 8'hE0;
                end

                BRAKING: begin
                    // Gradual stop
                    if (pwm_duty > 8'd4)
                        pwm_duty <= pwm_duty - 4;
                    else
                        pwm_duty <= 8'b0;
                end

                FAULT_ST: begin
                    pwm_duty <= 8'b0;
                    fault <= 1'b1;
                end

                COOLDOWN: begin
                    pwm_duty <= 8'b0;
                    thermal_counter <= thermal_counter + 1;
                end
            endcase
        end
    end

    // POWER OPT: clock gated speed_error
    always @(posedge speed_error_clk or negedge rst_n) begin
        if (!rst_n) begin
            speed_error <= 9'b0;
        end else begin
            speed_error <= {1'b0, target_speed} - {1'b0, sensor_speed};
        end
    end

    // POWER OPT: clock gated error_sum
    always @(posedge error_sum_clk or negedge rst_n) begin
        if (!rst_n) begin
            error_sum <= 9'b0;
        end else begin
            if (state == IDLE) begin
                error_sum <= 9'b0;
            end else begin
                // Integral term (accumulate error)
                if (!speed_error[8] && error_sum < 9'h0FF)
                    error_sum <= error_sum + {{7{1'b0}}, speed_error[1:0]};
                else if (speed_error[8] && error_sum > 0)
                    error_sum <= error_sum - 1;
            end
        end
    end

    // Next state logic
    always @(*) begin
        next_state = state;
        case (state)
            IDLE: begin
                if (enable)
                    next_state = STARTUP;
            end
            STARTUP: begin
                if (stall_detected || overcurrent)
                    next_state = FAULT_ST;
                else if (ramp_counter >= target_speed)
                    next_state = RUNNING;
            end
            RUNNING: begin
                if (stall_detected || overcurrent)
                    next_state = FAULT_ST;
                else if (!enable)
                    next_state = BRAKING;
            end
            BRAKING: begin
                if (pwm_duty == 0)
                    next_state = COOLDOWN;
            end
            FAULT_ST: begin
                if (fault_clear)
                    next_state = COOLDOWN;
            end
            COOLDOWN: begin
                if (thermal_counter >= 6'd63)
                    next_state = IDLE;
            end
            default: next_state = IDLE;
        endcase
    end

endmodule