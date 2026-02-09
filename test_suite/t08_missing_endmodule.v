module debouncer(
    input clk,
    input rst_n,
    input btn_in,
    output reg btn_out
);
    reg [15:0] counter;
    reg btn_sync1, btn_sync2;
    reg btn_stable;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            btn_sync1 <= 0;
            btn_sync2 <= 0;
        end else begin
            btn_sync1 <= btn_in;
            btn_sync2 <= btn_sync1;
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            counter <= 0;
            btn_stable <= 0;
            btn_out <= 0;
        end else begin
            if (btn_sync2 != btn_stable) begin
                counter <= counter + 1;
                if (counter == 16'hFFFF) begin
                    btn_stable <= btn_sync2;
                    btn_out <= btn_sync2;
                    counter <= 0;
                end
            end else begin
                counter <= 0;
            end
        end
    end
